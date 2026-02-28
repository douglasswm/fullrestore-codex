"""MCP server implementation for FullRestore.

Implements the Model Context Protocol (MCP) to expose FullRestore
functionality to Claude Code and other MCP clients.
"""

import asyncio
import json
import logging
import sys
from typing import Any

from src.mcp.tools import MCP_TOOLS, TOOL_HANDLERS

logger = logging.getLogger(__name__)


class MCPServer:
    """MCP Server for FullRestore integration with Claude Code.

    Implements the MCP protocol to expose FullRestore tools for:
    - Repository analysis
    - Infrastructure proposal generation
    - Terraform planning and applying
    - Deployment status monitoring
    """

    def __init__(self) -> None:
        """Initialize MCP server."""
        self.server_info = {
            "name": "fullrestore-mcp",
            "version": "0.1.0",
            "description": "FullRestore infrastructure deployment assistant",
        }

    async def handle_request(self, request: dict[str, Any]) -> dict[str, Any]:
        """Handle an MCP request.

        Args:
            request: MCP protocol request

        Returns:
            MCP protocol response
        """
        method = request.get("method")
        params = request.get("params", {})
        request_id = request.get("id")

        try:
            if method == "initialize":
                result = self._handle_initialize(params)
            elif method == "tools/list":
                result = self._handle_list_tools()
            elif method == "tools/call":
                result = await self._handle_tool_call(params)
            elif method == "resources/list":
                result = self._handle_list_resources()
            elif method == "resources/read":
                result = await self._handle_read_resource(params)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32601,
                        "message": f"Unknown method: {method}",
                    },
                }

            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": result,
            }

        except Exception as e:
            logger.exception(f"MCP request error: {e}")
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32603,
                    "message": str(e),
                },
            }

    def _handle_initialize(self, _params: dict[str, Any]) -> dict[str, Any]:
        """Handle initialize request.

        Returns:
            Server capabilities
        """
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"listChanged": False},
            },
            "serverInfo": self.server_info,
        }

    def _handle_list_tools(self) -> dict[str, Any]:
        """Handle tools/list request.

        Returns:
            List of available tools
        """
        return {"tools": MCP_TOOLS}

    async def _handle_tool_call(self, params: dict[str, Any]) -> dict[str, Any]:
        """Handle tools/call request.

        Args:
            params: Tool call parameters (name, arguments)

        Returns:
            Tool execution result
        """
        tool_name = params.get("name")
        arguments = params.get("arguments", {})

        if tool_name not in TOOL_HANDLERS:
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Unknown tool: {tool_name}",
                    }
                ],
                "isError": True,
            }

        handler = TOOL_HANDLERS[tool_name]

        try:
            result = await handler(**arguments)

            return {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, indent=2),
                    }
                ],
                "isError": False,
            }

        except Exception as e:
            logger.exception(f"Tool execution error: {tool_name}")
            return {
                "content": [
                    {
                        "type": "text",
                        "text": f"Error executing {tool_name}: {e}",
                    }
                ],
                "isError": True,
            }

    def _handle_list_resources(self) -> dict[str, Any]:
        """Handle resources/list request.

        Returns:
            List of available resources
        """
        # Resources could include: proposals, deployments, repositories
        return {
            "resources": [
                {
                    "uri": "fullrestore://proposals",
                    "name": "Infrastructure Proposals",
                    "description": "List of infrastructure proposals",
                    "mimeType": "application/json",
                },
                {
                    "uri": "fullrestore://deployments",
                    "name": "Deployments",
                    "description": "List of deployments",
                    "mimeType": "application/json",
                },
                {
                    "uri": "fullrestore://repositories",
                    "name": "Repositories",
                    "description": "Connected GitHub repositories",
                    "mimeType": "application/json",
                },
            ]
        }

    async def _handle_read_resource(self, params: dict[str, Any]) -> dict[str, Any]:
        """Handle resources/read request.

        Args:
            params: Resource read parameters (uri)

        Returns:
            Resource contents
        """
        uri = params.get("uri", "")

        # Map URIs to their empty resource responses
        resource_map = {
            "fullrestore://proposals": {"proposals": [], "total": 0},
            "fullrestore://deployments": {"deployments": [], "total": 0},
            "fullrestore://repositories": {"repositories": [], "total": 0},
        }

        if uri in resource_map:
            return {
                "contents": [
                    {
                        "uri": uri,
                        "mimeType": "application/json",
                        "text": json.dumps(resource_map[uri]),
                    }
                ]
            }

        return {
            "contents": [
                {
                    "uri": uri,
                    "mimeType": "text/plain",
                    "text": f"Unknown resource: {uri}",
                }
            ]
        }


async def run_stdio_server() -> None:
    """Run MCP server over stdio.

    This is the standard transport for Claude Code integration.
    """
    server = MCPServer()

    logger.info("Starting FullRestore MCP server (stdio)")

    # Read from stdin, write to stdout
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    await asyncio.get_event_loop().connect_read_pipe(lambda: protocol, sys.stdin)

    writer_transport, writer_protocol = await asyncio.get_event_loop().connect_write_pipe(
        asyncio.streams.FlowControlMixin, sys.stdout
    )
    writer = asyncio.StreamWriter(writer_transport, writer_protocol, reader, asyncio.get_event_loop())

    while True:
        try:
            # Read Content-Length header
            header = await reader.readline()
            if not header:
                break

            header_str = header.decode("utf-8").strip()
            if header_str.startswith("Content-Length:"):
                content_length = int(header_str.split(":")[1].strip())

                # Read blank line
                await reader.readline()

                # Read content
                content = await reader.readexactly(content_length)
                request = json.loads(content.decode("utf-8"))

                # Handle request
                response = await server.handle_request(request)

                # Send response
                response_bytes = json.dumps(response).encode("utf-8")
                response_header = f"Content-Length: {len(response_bytes)}\r\n\r\n"
                writer.write(response_header.encode("utf-8"))
                writer.write(response_bytes)
                await writer.drain()

        except Exception as e:
            logger.exception(f"MCP server error: {e}")
            break

    logger.info("MCP server stopped")
