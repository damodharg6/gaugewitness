"""The only two ways into the plant's network. Both can read and neither can write."""

import httpx
from asyncua.client import Client
from asyncua.common.node import Node


class HttpCamera:
    """A camera that gives one picture for each request, as almost every network camera does."""

    def __init__(self, url: str, timeout: float = 0.8) -> None:
        self._url = url
        self._http = httpx.AsyncClient(timeout=timeout)

    async def picture(self) -> bytes:
        answer = await self._http.get(self._url)
        answer.raise_for_status()
        return answer.content

    async def close(self) -> None:
        await self._http.aclose()


class OpcUaTags:
    """Reads all tags in one request, so that they belong to the same moment."""

    def __init__(self, url: str, folder: str, timeout: float = 2.0) -> None:
        self._client = Client(url, timeout=timeout)
        self._folder = folder
        self._names: list[str] = []
        self._nodes: list[Node] = []

    async def open(self) -> None:
        await self._client.connect()
        for folder in await self._client.nodes.objects.get_children():
            if (await folder.read_browse_name()).Name == self._folder:
                self._nodes = await folder.get_variables()
        self._names = [str((await node.read_browse_name()).Name) for node in self._nodes]
        if not self._names:
            raise ConnectionError(f"the server has no folder {self._folder!r} with values")

    async def read(self) -> dict[str, float]:
        """A tag that cannot be read right now is left out; the library returns an error object in its place."""
        values = await self._client.read_values(self._nodes)
        pairs = zip(self._names, values, strict=True)
        return {name: float(value) for name, value in pairs if isinstance(value, int | float)}

    async def close(self) -> None:
        await self._client.disconnect()
