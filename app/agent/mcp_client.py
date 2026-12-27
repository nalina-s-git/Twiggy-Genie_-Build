import os
import httpx2

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


MCP_SERVER_URL = os.getenv("MCP_SERVER_URL") or f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp/"


async def get_mcp_tools(token: str):
    """Discover available tools from the authenticated MCP server."""

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0
    ) as http_client:

        async with streamable_http_client(
            MCP_SERVER_URL,
            http_client=http_client,
            terminate_on_close=False
        ) as (read_stream, write_stream):

            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                result = await session.list_tools()

                return [
                    {
                        "name": tool.name,
                        "description": tool.description or "",
                        "input_schema": tool.input_schema
                    }
                    for tool in result.tools
                ]



async def call_mcp_tool(
    token: str,
    tool_name: str,
    arguments: dict
):
    """Execute an MCP tool using the authenticated user's token."""

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0
    ) as http_client:

        async with streamable_http_client(
            MCP_SERVER_URL,
            http_client=http_client,
            terminate_on_close=False
        ) as (read_stream, write_stream):

            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()

                result = await session.call_tool(
                    tool_name,
                    arguments
                )

                structured_content = getattr(
                    result,
                    "structuredContent",
                    None
                )

                if structured_content is None:
                    structured_content = getattr(
                        result,
                        "structured_content",
                        None
                    )

                return {
                    "is_error": result.is_error,
                    "content": [
                        item.text
                        for item in result.content
                        if hasattr(item, "text")
                    ],
                    "structuredContent": structured_content
                }
