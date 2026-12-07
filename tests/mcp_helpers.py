"""Shared helpers of the MCP tests: render a tool and run its snippet."""
from typing import Any

from chemotion_api.mcp import catalog


def run_snippet(source: str, instance: Any) -> Any:
    """Run a rendered snippet as a caller would, with ``instance`` in scope; return its ``result``."""
    scope: dict[str, Any] = {"instance": instance}
    exec(compile(source, "<mcp snippet>", "exec"), scope)
    return scope["result"]


def run_tool(name: str, arguments: dict[str, Any], instance: Any) -> Any:
    """Render tool ``name`` for ``arguments`` and run the snippet against ``instance``."""
    return run_snippet(catalog.call(name, arguments), instance)
