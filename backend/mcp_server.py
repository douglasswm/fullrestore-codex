#!/usr/bin/env python3
"""MCP Server entry point for FullRestore.

Run as standalone MCP server for Claude Code integration:
    python -m mcp_server

Or directly:
    python mcp_server.py

Configure in Claude Code settings:
    {
        "mcpServers": {
            "fullrestore": {
                "command": "python",
                "args": ["-m", "mcp_server"],
                "cwd": "/path/to/fullrestore/backend"
            }
        }
    }
"""

import asyncio
import logging
import sys

# Configure logging to stderr (stdout is for MCP protocol)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)

logger = logging.getLogger(__name__)


def main() -> None:
    """Run the MCP server."""
    from src.mcp import run_stdio_server

    logger.info("Starting FullRestore MCP server")

    try:
        asyncio.run(run_stdio_server())
    except KeyboardInterrupt:
        logger.info("MCP server stopped by user")
    except Exception as e:
        logger.exception(f"MCP server error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
