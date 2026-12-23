"""Where the log is kept: PostgreSQL for the real system, a list for tests."""

import asyncio
import hashlib
import json

import asyncpg

from gaugewitness.domain.ledger import Entry, first_broken, following

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger (
    number bigint PRIMARY KEY,
    body   text NOT NULL,
    before char(64) NOT NULL UNIQUE,
    mark   char(64) NOT NULL UNIQUE,
    stored timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS evidence (
    mark    char(64) PRIMARY KEY,
    picture bytea NOT NULL,
    stored  timestamptz NOT NULL DEFAULT now()
);
CREATE OR REPLACE FUNCTION ledger_is_final() RETURNS trigger LANGUAGE plpgsql AS
$$ BEGIN RAISE EXCEPTION 'the ledger only grows'; END $$;
CREATE OR REPLACE TRIGGER ledger_final BEFORE UPDATE OR DELETE ON ledger
    FOR EACH ROW EXECUTE FUNCTION ledger_is_final();
CREATE OR REPLACE TRIGGER ledger_kept BEFORE TRUNCATE ON ledger
    FOR EACH STATEMENT EXECUTE FUNCTION ledger_is_final();
"""


def _entry(row: asyncpg.Record) -> Entry:
    return Entry(row["number"], json.loads(row["body"]), row["before"], row["mark"])


class PostgresLedger:
    def __init__(self, url: str) -> None:
        self._url = url

    async def open(self) -> None:
        self.pool = await asyncpg.create_pool(self._url, min_size=1, max_size=4)
        await self.pool.execute(SCHEMA)

    async def append(self, body: dict[str, object]) -> Entry:
        async with self.pool.acquire() as line, line.transaction():
            await line.execute("LOCK TABLE ledger IN EXCLUSIVE MODE")  # one writer at a time keeps one chain
            row = await line.fetchrow("SELECT * FROM ledger ORDER BY number DESC LIMIT 1")
            entry = following(_entry(row) if row else None, body)
            text = json.dumps(entry.body, ensure_ascii=False, allow_nan=False)
            await line.execute(
                "INSERT INTO ledger (number, body, before, mark) VALUES ($1, $2, $3, $4)",
                entry.number,
                text,
                entry.before,
                entry.mark,
            )
        return entry

    async def newest(self, count: int) -> list[Entry]:
        rows = await self.pool.fetch("SELECT * FROM ledger ORDER BY number DESC LIMIT $1", count)
        return [_entry(row) for row in rows]

    async def broken_at(self) -> int | None:
        return first_broken([_entry(r) for r in await self.pool.fetch("SELECT * FROM ledger ORDER BY number")])

    async def close(self) -> None:
        await self.pool.close()


class PostgresEvidence:
    def __init__(self, ledger: PostgresLedger) -> None:
        self._ledger = ledger

    async def keep(self, picture: bytes) -> str:
        mark = hashlib.sha256(picture).hexdigest()
        order = "INSERT INTO evidence (mark, picture) VALUES ($1, $2) ON CONFLICT DO NOTHING"
        await self._ledger.pool.execute(order, mark, picture)
        return mark

    async def fetch(self, mark: str) -> bytes | None:
        found = await self._ledger.pool.fetchval("SELECT picture FROM evidence WHERE mark = $1", mark)
        return None if found is None else bytes(found)


class MemoryEvidence:
    def __init__(self) -> None:
        self._pictures: dict[str, bytes] = {}

    async def keep(self, picture: bytes) -> str:
        mark = hashlib.sha256(picture).hexdigest()
        self._pictures[mark] = picture
        return mark

    async def fetch(self, mark: str) -> bytes | None:
        return self._pictures.get(mark)


class MemoryLedger:
    def __init__(self) -> None:
        self.entries: list[Entry] = []
        self._one = asyncio.Lock()

    async def append(self, body: dict[str, object]) -> Entry:
        async with self._one:
            self.entries.append(following(self.entries[-1] if self.entries else None, body))
            return self.entries[-1]

    async def newest(self, count: int) -> list[Entry]:
        return self.entries[::-1][:count]

    async def broken_at(self) -> int | None:
        return first_broken(self.entries)
