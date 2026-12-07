"""The stdio MCP server. This is the only module that imports the MCP SDK."""
import logging
import sys
from typing import Any

# The SDK comes first: without the `mcp` extra its dependency anyio is missing too, and
# `chemotion_api mcp` only turns a missing `mcp` module into the install hint.
import mcp.types as types
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server

import anyio

from chemotion_api.mcp import catalog
from chemotion_api.mcp.render import client_version

logger = logging.getLogger("chemotion_api.mcp")


def _to_sdk_tool(tool: catalog.Tool) -> types.Tool:
    return types.Tool(
        name=tool.name,
        description=tool.description,
        input_schema=tool.input_schema,
        annotations=types.ToolAnnotations(
            read_only_hint=tool.effect == "read",
            destructive_hint=tool.effect == "destructive",
            open_world_hint=False,
        ),
    )


async def _list_tools(ctx: ServerRequestContext[Any], params: types.PaginatedRequestParams | None) -> types.ListToolsResult:
    return types.ListToolsResult(tools=[_to_sdk_tool(t) for t in catalog.active().values()])


async def _call_tool(ctx: ServerRequestContext[Any], params: types.CallToolRequestParams) -> types.CallToolResult:
    try:
        text = catalog.call(params.name, params.arguments)
    except catalog.ToolError as e:
        logger.info("rejected call of %s: %s", params.name, e)
        return types.CallToolResult(content=[types.TextContent(text=str(e))], is_error=True)
    return types.CallToolResult(content=[types.TextContent(text=text)])


def create_server() -> Server[Any]:
    """The server object, without a transport (the tests connect to it in memory)."""
    return Server("chemotion-api", version=client_version(), on_list_tools=_list_tools, on_call_tool=_call_tool)


async def serve() -> None:
    """Serve over stdio until the client closes it."""
    server = create_server()
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def run(extended: bool = False) -> None:
    """Entry point of ``chemotion_api mcp``. Logs go to stderr; stdout belongs to the protocol.

    :param extended: also offer the tools beyond the minimum list (``--extended``)
    """
    catalog.set_extended(extended)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    anyio.run(serve)
