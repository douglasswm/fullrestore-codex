"""MCP (Model Context Protocol) server for FullRestore.

Provides integration with Claude Code and other MCP clients.
"""

from src.mcp.server import MCPServer, run_stdio_server
from src.mcp.tools import MCP_TOOLS, TOOL_HANDLERS

__all__ = [
    "MCP_TOOLS",
    "TOOL_HANDLERS",
    "MCPServer",
    "run_stdio_server",
]
