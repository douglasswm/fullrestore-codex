"""Codex App Server API router.

Exposes an authenticated JSON-RPC endpoint backed by the Codex adapter service.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from src.api.middleware.auth import get_current_user
from src.codex_appserver.service import codex_appserver_service
from src.config.settings import get_settings

router = APIRouter(prefix="/codex/appserver", tags=["codex-appserver"])


class RPCRequest(BaseModel):
    """JSON-RPC request envelope."""

    jsonrpc: str = Field(default="2.0")
    id: str | int | None = Field(default=None)
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


@router.post("/rpc")
async def rpc_endpoint(
    request: RPCRequest,
    current_user=Depends(get_current_user),
) -> dict[str, Any]:
    """Handle Codex App Server RPC calls for an authenticated user."""
    settings = get_settings()
    if not settings.codex_appserver_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found",
        )

    user_uuid = await current_user.get_db_user_id()
    if not user_uuid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    canary_allowlist = settings.codex_appserver_canary_set
    if canary_allowlist and str(user_uuid) not in canary_allowlist:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Codex App Server is not enabled for this user",
        )

    request_payload = request.model_dump(mode="json")
    return await codex_appserver_service.handle_rpc(
        request=request_payload,
        user_id=str(user_uuid),
        github_username=current_user.github_username,
    )
