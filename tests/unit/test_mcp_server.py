"""Offline end-to-end tests of the MCP server with the SDK client (in memory and over stdio)."""
import sys

import anyio
import pytest
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from chemotion_api.mcp import catalog
from chemotion_api.mcp.render import client_version
from chemotion_api.mcp.server import create_server


def run(coro_fn):
    result = {}

    async def main():
        result["v"] = await coro_fn()
    anyio.run(main)
    return result["v"]


def test_list_tools_in_memory():
    async def go():
        async with Client(create_server()) as c:
            return c.server_info, (await c.list_tools()).tools
    info, tools = run(go)
    assert info.name == "chemotion-api" and info.version == client_version()
    reg = catalog.registry()
    assert {t.name for t in tools} == set(reg)
    for t in tools:
        assert t.input_schema == reg[t.name].input_schema
        assert t.annotations.read_only_hint is (reg[t.name].effect == "read")


def test_call_tool_returns_one_text_block_with_source():
    async def go():
        async with Client(create_server()) as c:
            return await c.call_tool("get_reaction", {"id": 5})
    res = run(go)
    assert not res.is_error and len(res.content) == 1
    assert res.content[0].text == catalog.call("get_reaction", {"id": 5})


@pytest.mark.parametrize("name, args, needle", [
    ("get_reaction", {}, "required"),
    ("get_reaction", {"id": 0}, "minimum"),
    ("get_reaction", {"id": "1"}, "integer"),
    ("get_reaction", {"id": 1, "x": 2}, "unexpected"),
    ("nope", {}, "Unknown tool"),
])
def test_bad_calls_are_error_results(name, args, needle):
    async def go():
        async with Client(create_server()) as c:
            return await c.call_tool(name, args)
    res = run(go)
    assert res.is_error and len(res.content) == 1 and needle in res.content[0].text


def test_stdio_subprocess_end_to_end():
    params = StdioServerParameters(command=sys.executable, args=["-m", "chemotion_api", "mcp"])

    async def go():
        async with Client(params) as c:
            tools = (await c.list_tools()).tools
            ok = await c.call_tool("get_reaction", {"id": 9})
            bad = await c.call_tool("get_reaction", {"id": -1})
            return tools, ok, bad
    tools, ok, bad = run(go)
    assert "get_reaction" in {t.name for t in tools}
    assert ok.content[0].text.endswith("result = reactions.reaction_data(reaction)\n") and not ok.is_error
    assert bad.is_error


def _stdio(*flags):
    return StdioServerParameters(command=sys.executable, args=["-m", "chemotion_api", "mcp", *flags])


def test_stdio_lists_exactly_the_active_tools_and_replies_are_text_only():
    async def go():
        async with Client(_stdio()) as c:
            tools = (await c.list_tools()).tools
            replies = [await c.call_tool("get_reaction", {"id": 3}), await c.call_tool("get_reaction", {"id": "x"}),
                       await c.call_tool("nope", {})]
            return tools, replies
    tools, replies = run(go)
    assert {t.name for t in tools} == set(catalog.active()) and len(tools) == 71
    ok, schema_error, unknown = replies
    assert not ok.is_error and ok.content[0].text == catalog.call("get_reaction", {"id": 3})
    assert schema_error.is_error and "Invalid arguments for get_reaction" in schema_error.content[0].text
    assert unknown.is_error
    for reply in replies:
        assert len(reply.content) == 1 and reply.content[0].type == "text"
        assert not getattr(reply, "structured_content", None)


def test_stdio_extended_flag_lists_the_same_set_while_no_tool_is_extended():
    async def go():
        async with Client(_stdio("--extended")) as c:
            return (await c.list_tools()).tools
    tools = run(go)
    assert not any(t.extended for t in catalog.registry().values())  # M8 adds the first one
    assert {t.name for t in tools} == set(catalog.registry())
