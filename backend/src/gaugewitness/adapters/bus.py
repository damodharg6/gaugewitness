"""Messages between the services: NATS JetStream for the real system, a small stand-in for tests."""

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator

import nats
from nats.js.api import AckPolicy, ConsumerConfig, DeliverPolicy, RetentionPolicy, StreamConfig
from nats.js.errors import NotFoundError

STREAM = "WITNESS"
KEEP_SECONDS = 6 * 3600


class NatsBus:
    """Keeps six hours of messages. A service that was away continues where it stopped.

    Every message has a key, so sending it twice after a lost answer does not count it twice.
    """

    def __init__(self, url: str) -> None:
        self._url = url

    async def open(self) -> None:
        self._nats = await nats.connect(self._url, max_reconnect_attempts=-1, reconnect_time_wait=1)
        self._stream = self._nats.jetstream()
        plan = StreamConfig(
            name=STREAM,
            subjects=["witness.>"],
            retention=RetentionPolicy.LIMITS,
            max_age=KEEP_SECONDS,
            duplicate_window=120,
        )
        try:
            await self._stream.stream_info(STREAM)
        except NotFoundError:
            await self._stream.add_stream(plan)

    async def publish(self, subject: str, data: bytes, *, key: str) -> None:
        await self._stream.publish(subject, data, headers={"Nats-Msg-Id": key})

    async def listen(self, subject: str, reader: str) -> AsyncIterator[bytes]:
        plan = ConsumerConfig(
            durable_name=reader,
            ack_policy=AckPolicy.EXPLICIT,
            ack_wait=30,
            deliver_policy=DeliverPolicy.NEW,
            max_ack_pending=512,
        )
        inbox = await self._stream.subscribe(subject, durable=reader, config=plan, manual_ack=True)
        async for message in inbox.messages:
            yield message.data
            await message.ack()  # only after the reader has finished with it

    async def shout(self, subject: str, data: bytes) -> None:
        await self._nats.publish(subject, data)

    async def overhear(self, subject: str) -> AsyncIterator[bytes]:
        inbox = await self._nats.subscribe(subject, pending_msgs_limit=8)
        async for message in inbox.messages:
            yield message.data

    async def close(self) -> None:
        await self._nats.drain()


class MemoryBus:
    def __init__(self) -> None:
        self._inboxes: dict[str, list[asyncio.Queue[bytes]]] = defaultdict(list)
        self._keys: set[str] = set()

    async def publish(self, subject: str, data: bytes, *, key: str) -> None:
        if key in self._keys:
            return
        self._keys.add(key)
        await self.shout(subject, data)

    async def shout(self, subject: str, data: bytes) -> None:
        for name, inboxes in self._inboxes.items():
            if name == subject or (name.endswith(">") and subject.startswith(name[:-1])):
                for inbox in inboxes:
                    inbox.put_nowait(data)

    async def listen(self, subject: str, reader: str) -> AsyncIterator[bytes]:
        inbox: asyncio.Queue[bytes] = asyncio.Queue()
        self._inboxes[subject].append(inbox)
        while True:
            yield await inbox.get()

    def overhear(self, subject: str) -> AsyncIterator[bytes]:
        return self.listen(subject, "")
