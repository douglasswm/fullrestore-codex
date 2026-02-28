#!/usr/bin/env python3
"""Codex App Server stdio entry point for local integration.

Run as standalone process:
    python -m codex_appserver

Phase 1 note:
- stdio mode expects `params.user_id` (UUID) for user-scoped methods
- authenticated HTTP mode is available at `/api/codex/appserver/rpc`
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any

from src.codex_appserver.service import codex_appserver_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

DUMMY_USER_ID = "00000000-0000-0000-0000-000000000000"


async def run_stdio_server() -> None:
    """Run the Codex App Server adapter over stdio."""
    logger.info("Starting FullRestore Codex App Server adapter (stdio)")

    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await asyncio.get_event_loop().connect_read_pipe(lambda: protocol, sys.stdin)

    writer_transport, writer_protocol = await asyncio.get_event_loop().connect_write_pipe(
        asyncio.streams.FlowControlMixin, sys.stdout
    )
    writer = asyncio.StreamWriter(writer_transport, writer_protocol, reader, asyncio.get_event_loop())

    while True:
        try:
            header = await reader.readline()
            if not header:
                break

            header_str = header.decode("utf-8").strip()
            if not header_str.startswith("Content-Length:"):
                continue

            content_length = int(header_str.split(":", maxsplit=1)[1].strip())

            # Consume blank line between headers and body
            await reader.readline()

            body = await reader.readexactly(content_length)
            request = json.loads(body.decode("utf-8"))

            params: dict[str, Any] = request.get("params") or {}
            user_id_raw = params.get("user_id")
            user_id = user_id_raw if isinstance(user_id_raw, str) and user_id_raw else DUMMY_USER_ID

            # Avoid passing user_id through method params to downstream handlers
            if isinstance(params, dict) and "user_id" in params:
                params = {k: v for k, v in params.items() if k != "user_id"}
                request["params"] = params

            response = await codex_appserver_service.handle_rpc(
                request=request,
                user_id=user_id,
            )

            response_bytes = json.dumps(response).encode("utf-8")
            response_header = f"Content-Length: {len(response_bytes)}\r\n\r\n"
            writer.write(response_header.encode("utf-8"))
            writer.write(response_bytes)
            await writer.drain()

        except Exception as exc:  # pragma: no cover - defensive IO guard
            logger.exception("Codex App Server stdio error: %s", exc)
            break

    logger.info("Codex App Server adapter stopped")


def main() -> None:
    """Program entry point."""
    try:
        asyncio.run(run_stdio_server())
    except KeyboardInterrupt:
        logger.info("Codex App Server adapter stopped by user")


if __name__ == "__main__":
    main()

