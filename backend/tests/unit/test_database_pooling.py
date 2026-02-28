"""Tests for loop-scoped asyncpg pool caching."""

from types import SimpleNamespace

import pytest

from src.config import database


class _DummyPool:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_get_async_pool_caches_per_event_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    await database.close_all_pools()

    created_pools: list[_DummyPool] = []

    async def fake_create_pool(*_args, **_kwargs):
        pool = _DummyPool()
        created_pools.append(pool)
        return pool

    loop_a = object()
    loop_b = object()
    current_loop = {"value": loop_a}

    monkeypatch.setattr(database.asyncpg, "create_pool", fake_create_pool)
    monkeypatch.setattr(database.asyncio, "get_running_loop", lambda: current_loop["value"])
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: SimpleNamespace(database_url="postgresql+asyncpg://u:p@localhost:5432/db"),
    )

    pool_a_first = await database.get_async_pool()
    pool_a_second = await database.get_async_pool()

    current_loop["value"] = loop_b
    pool_b = await database.get_async_pool()

    assert pool_a_first is pool_a_second
    assert pool_b is not pool_a_first
    assert len(created_pools) == 2

    await database.close_all_pools()


@pytest.mark.asyncio
async def test_close_pool_only_closes_current_loop_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    await database.close_all_pools()

    created_pools: list[_DummyPool] = []

    async def fake_create_pool(*_args, **_kwargs):
        pool = _DummyPool()
        created_pools.append(pool)
        return pool

    loop_a = object()
    loop_b = object()
    current_loop = {"value": loop_a}

    monkeypatch.setattr(database.asyncpg, "create_pool", fake_create_pool)
    monkeypatch.setattr(database.asyncio, "get_running_loop", lambda: current_loop["value"])
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: SimpleNamespace(database_url="postgresql+asyncpg://u:p@localhost:5432/db"),
    )

    pool_a = await database.get_async_pool()
    current_loop["value"] = loop_b
    pool_b = await database.get_async_pool()

    current_loop["value"] = loop_a
    await database.close_pool()

    assert pool_a.closed is True
    assert pool_b.closed is False

    current_loop["value"] = loop_b
    await database.close_pool()

    assert pool_b.closed is True
