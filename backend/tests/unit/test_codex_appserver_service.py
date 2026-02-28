"""Unit tests for Codex App Server Phase 1 adapter service."""

from uuid import uuid4

import pytest

from src.codex_appserver.service import (
    CodexAppServerService,
    RPCErrorCode,
)


@pytest.fixture
def service() -> CodexAppServerService:
    """Create isolated service instance per test."""
    return CodexAppServerService()


@pytest.mark.asyncio
async def test_initialize_returns_capabilities(service: CodexAppServerService) -> None:
    """Initialize should return adapter metadata and method list."""
    response = await service.handle_rpc(
        request={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {},
        },
        user_id=str(uuid4()),
    )

    assert response.get("result") is not None
    assert response["result"]["server"]["name"] == "fullrestore-codex-appserver"
    assert "thread/new" in response["result"]["methods"]


@pytest.mark.asyncio
async def test_unknown_method_returns_method_not_found(service: CodexAppServerService) -> None:
    """Unknown method should return JSON-RPC method not found error."""
    response = await service.handle_rpc(
        request={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "does/not/exist",
            "params": {},
        },
        user_id=str(uuid4()),
    )

    assert response.get("error") is not None
    assert response["error"]["code"] == RPCErrorCode.METHOD_NOT_FOUND


@pytest.mark.asyncio
async def test_invalid_params_type_returns_error(service: CodexAppServerService) -> None:
    """Non-object params should return invalid params error."""
    response = await service.handle_rpc(
        request={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "initialize",
            "params": [],
        },
        user_id=str(uuid4()),
    )

    assert response.get("error") is not None
    assert response["error"]["code"] == RPCErrorCode.INVALID_PARAMS


@pytest.mark.asyncio
async def test_turn_get_missing_returns_not_found(service: CodexAppServerService) -> None:
    """turn/get should return not found when turn ID is unknown."""
    response = await service.handle_rpc(
        request={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "turn/get",
            "params": {"turn_id": "missing-turn-id"},
        },
        user_id=str(uuid4()),
    )

    assert response.get("error") is not None
    assert response["error"]["code"] == RPCErrorCode.NOT_FOUND

