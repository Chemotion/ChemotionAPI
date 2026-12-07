"""Helpers shared by the offline tests of the M3 tool modules."""
import ast
from typing import Any

import pytest

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments

HOSTILE = "'); __import__('os').system('x') #\"\"\"\n\\"


def check(name: str, args: dict[str, Any]) -> str:
    """Render ``name`` for ``args``; assert it parses and calls only what the tool declares."""
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    return source


def rejects(name: str, args: dict[str, Any]) -> None:
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


def literal_strings(source: str) -> list[str]:
    return [n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def hostile_stays_literal(name: str, args: dict[str, Any]) -> None:
    """The hostile text is inside one string literal and adds no call."""
    source = check(name, args)
    assert HOSTILE in literal_strings(source)
    assert not any(isinstance(n, ast.Import) and n.names[0].name == "os" for n in ast.walk(ast.parse(source)))
    assert "system" not in {n.func.attr for n in ast.walk(ast.parse(source))
                            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}


__all__ = ["check", "rejects", "hostile_stays_literal", "HOSTILE"]
