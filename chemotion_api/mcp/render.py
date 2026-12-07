"""Rendering Python source for MCP tools: literal encoding and the snippet builder.

User data enters a snippet only through :func:`lit`. Identifiers, imports and call targets come
from the tool's template. No MCP SDK is imported here.
"""
import ast
import keyword
import math
import re
import sys
from importlib.metadata import version
from typing import Any

EFFECTS = ("read", "write", "destructive")


class UnrenderableValue(ValueError):
    """A user value that :func:`lit` cannot encode: the caller's argument is at fault, not the template."""

_IDENT_PATH = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*")


def _same(a: Any, b: Any) -> bool:
    """Strict structural equality: ``True`` is not ``1``, ``-0.0`` is not ``0.0``."""
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        return a == b and math.copysign(1.0, a) == math.copysign(1.0, b)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return list(a) == list(b) and all(_same(a[k], b[k]) for k in a)
    return bool(a == b)


def _check(value: Any) -> None:
    if value is None or type(value) in (bool, int, str):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"cannot render a non-finite float: {value!r}")
        return
    if type(value) is list:
        for item in value:
            _check(item)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError(f"cannot render a dict key of type {type(key).__name__}: {key!r}")
            _check(item)
        return
    raise ValueError(f"cannot render a value of type {type(value).__name__}")


def lit(value: Any) -> str:
    """Return the Python literal for a JSON value.

    Accepted: ``str``, ``int``, finite ``float``, ``bool``, ``None``, ``list`` and ``dict`` with
    ``str`` keys (exact types, no subclasses). The text is built with ``repr`` and checked to
    evaluate back to the same value with ``ast.literal_eval``.

    :raises ValueError: for any other value, or if the round trip does not reproduce it
    """
    try:
        _check(value)
    except RecursionError as e:
        raise UnrenderableValue("the value is nested too deeply") from e
    except ValueError as e:
        raise UnrenderableValue(str(e)) from e
    try:
        text = repr(value)
    except ValueError as e:  # an int with more digits than sys.get_int_max_str_digits() allows
        raise UnrenderableValue(f"cannot render the value: {e}") from e
    try:
        back = ast.literal_eval(text)
    except (ValueError, SyntaxError, RecursionError, MemoryError) as e:
        raise UnrenderableValue(f"literal does not round-trip: {e}") from e
    if not _same(value, back):
        raise UnrenderableValue("literal does not round-trip")
    return text


def _comment_text(text: str) -> str:
    """Make ``text`` safe for one comment line: control and line-break characters are escaped."""
    return "".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii") for c in text)


def client_version() -> str:
    """The installed ``chemotion-api`` version, which the server reports and snippets name."""
    return version("chemotion-api")


class Snippet:
    """Builder for one tool's output.

    ``Snippet("get_reaction", "read")`` then :meth:`add_import` / :meth:`add` lines, and
    :meth:`source` to get the text. Only a tool's template calls these; arguments go through
    :func:`lit` first.
    """

    def __init__(self, tool: str, effect: str, effect_text: str | None = None) -> None:
        if effect not in EFFECTS:
            raise ValueError(f"unknown effect {effect!r}")
        if not tool.isidentifier():
            raise ValueError(f"bad tool name {tool!r}")
        if effect == "destructive" and not effect_text:
            raise ValueError("a destructive snippet needs an effect text")
        self.tool = tool
        self.effect = effect
        self.effect_text = effect_text
        self._imports: list[str] = []
        self._lines: list[str] = []

    def add_import(self, module: str, *names: str) -> Snippet:
        """Add ``import module`` or ``from module import names``.

        The module must be ``chemotion_api`` (or a submodule) or a standard-library module.
        """
        top = module.split(".")[0]
        if not _IDENT_PATH.fullmatch(module) or (top != "chemotion_api" and top not in sys.stdlib_module_names):
            raise ValueError(f"import not allowed: {module!r}")
        for n in names:
            if not n.isidentifier() or keyword.iskeyword(n):
                raise ValueError(f"bad import name {n!r}")
        line = f"from {module} import {', '.join(names)}" if names else f"import {module}"
        if line not in self._imports:
            self._imports.append(line)
        return self

    def add(self, *lines: str) -> Snippet:
        """Append code lines (each a single line of template text)."""
        for line in lines:
            if any(c in line for c in "\n\r\x00"):
                raise ValueError("a snippet line must be a single line")
            self._lines.append(line)
        return self

    def assign(self, name: str, expression: str) -> Snippet:
        """Append ``name = expression``; ``name`` must be an identifier."""
        if not name.isidentifier() or keyword.iskeyword(name):
            raise ValueError(f"bad name {name!r}")
        return self.add(f"{name} = {expression}")

    def source(self) -> str:
        """The finished text: header, optional effect line, imports, body; one trailing newline.

        :raises SyntaxError: if the result does not parse (a template bug)
        """
        head = [f"# chemotion_api {client_version()} · {self.tool} ({self.effect})"]
        if self.effect_text:
            head.append(f"# Effect: {_comment_text(self.effect_text)}")
        text = "\n".join(head + self._imports + self._lines) + "\n"
        ast.parse(text)
        return text
