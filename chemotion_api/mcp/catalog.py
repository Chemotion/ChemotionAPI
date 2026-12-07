"""The tool registry: ``Tool``, discovery of ``tools/*.py`` modules, validation, rendering.

No MCP SDK is imported here.
"""
import ast
import importlib
import pkgutil
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Any, Literal

from jsonschema import Draft202012Validator

from chemotion_api.mcp.render import EFFECTS, Snippet, UnrenderableValue

Effect = Literal["read", "write", "destructive"]

_CALL = re.compile(r"[A-Za-z_]\w*\.[A-Za-z_]\w*")


class ToolError(Exception):
    """A call the server answers with an error result; the message is shown to the caller."""


class UnknownTool(ToolError):
    """The tool name is not registered."""


class InvalidArguments(ToolError):
    """The arguments do not match the tool's input schema."""


@dataclass(frozen=True)
class Tool:
    """One MCP tool: its schema and the template that renders its snippet (see the contract)."""

    name: str
    description: str
    input_schema: dict[str, Any]
    effect: Effect
    work_package: str
    calls: tuple[str, ...]
    render: Callable[[dict[str, Any]], Snippet]


def check_tool(tool: Tool) -> None:
    """Enforce the registration rules.

    :raises ValueError: if the tool breaks one (bad name or effect, malformed or open schema, a
        property without description, a destructive tool without a required ``confirm`` that is
        ``const: true``, a ``calls`` entry that is not ``Class.method``)
    """
    n = tool.name
    if not n.isidentifier():
        raise ValueError(f"tool name {n!r} is not an identifier")
    if tool.effect not in EFFECTS:
        raise ValueError(f"{n}: unknown effect {tool.effect!r}")
    if not tool.description.strip():
        raise ValueError(f"{n}: empty description")
    if not tool.calls or not all(_CALL.fullmatch(c) for c in tool.calls):
        raise ValueError(f"{n}: calls must be a non-empty tuple of 'Class.method'")
    schema = tool.input_schema
    Draft202012Validator.check_schema(schema)
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise ValueError(f"{n}: the input schema must be an object with additionalProperties: false")
    props = schema.get("properties", {})
    for p, spec in props.items():
        if not isinstance(spec, dict) or not spec.get("description"):
            raise ValueError(f"{n}: property {p!r} has no description")
    if tool.effect == "destructive":
        if props.get("confirm", {}).get("const") is not True or not _confirm_required(schema):
            raise ValueError(f"{n}: a destructive tool needs a 'confirm' property with const: true, required "
                             "at the top level or in the `then` of an `if` on its destructive actions")


def _confirm_required(schema: dict[str, Any]) -> bool:
    """Whether ``confirm`` is required at the top level or by an ``if``/``then`` (also inside ``allOf``).

    The tests of each mixed tool check that its destructive actions are the ones covered.
    """
    if "confirm" in schema.get("required", []):
        return True
    branches = [schema, *schema.get("allOf", [])]
    return any(isinstance(b, dict) and "if" in b and isinstance(b.get("then"), dict)
               and "confirm" in b["then"].get("required", []) for b in branches)


def build_registry(tools: list[Tool]) -> dict[str, Tool]:
    """Check each tool and index them by name.

    :raises ValueError: for a duplicate name or any rule of :func:`check_tool`
    """
    registry: dict[str, Tool] = {}
    for tool in tools:
        check_tool(tool)
        if tool.name in registry:
            raise ValueError(f"duplicate tool name {tool.name!r}")
        registry[tool.name] = tool
    return registry


@cache
def registry() -> dict[str, Tool]:
    """All tools of ``chemotion_api/mcp/tools/*.py``: each module's ``TOOLS`` list, in module order."""
    from chemotion_api.mcp import tools as package
    found: list[Tool] = []
    for info in sorted(pkgutil.iter_modules(package.__path__), key=lambda i: i.name):
        module = importlib.import_module(f"{package.__name__}.{info.name}")
        found.extend(getattr(module, "TOOLS", []))
    return build_registry(found)


def validate(tool: Tool, arguments: Any) -> None:
    """Check ``arguments`` against the tool's schema.

    :raises InvalidArguments: naming every argument path and the rule it broke
    """
    validator = Draft202012Validator(tool.input_schema)
    try:
        errors = sorted(validator.iter_errors(arguments), key=lambda e: [str(p) for p in e.absolute_path])
    except RecursionError as deep:
        raise InvalidArguments(f"Invalid arguments for {tool.name}: nested too deeply") from deep
    if errors:
        lines = []
        for e in errors:
            path = ".".join(str(p) for p in e.absolute_path) or "arguments"
            lines.append(f"{path}: {e.message} (rule: {e.validator})")
        raise InvalidArguments(f"Invalid arguments for {tool.name}: " + "; ".join(lines))


def call(name: str, arguments: dict[str, Any] | None) -> str:
    """Validate ``arguments`` for tool ``name`` and return its snippet source.

    :raises UnknownTool: if ``name`` is not registered
    :raises InvalidArguments: if the arguments break the schema
    """
    tool = registry().get(name)
    if tool is None:
        raise UnknownTool(f"Unknown tool {name!r}")
    args = {} if arguments is None else arguments
    validate(tool, args)
    try:
        snippet = tool.render(args)
    except UnrenderableValue as e:
        # lit() refuses a value it cannot render (an int beyond sys.get_int_max_str_digits(), say);
        # any other error is a template bug and propagates as one
        raise InvalidArguments(f"Invalid arguments for {tool.name}: {e}") from e
    return snippet.source()


def call_targets(source: str) -> set[str]:
    """The names called in a snippet: the attribute for ``x.method(...)``, the name for ``f(...)``.

    Receivers are not resolved (that would need type inference); a snippet's calls are checked by
    method name against the method part of the tool's ``calls`` entries, which is exact enough
    because ``Class.method`` names are unique per method in practice and the tests check the
    signatures in M7.2.
    """
    targets: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                targets.add(node.func.attr)
            elif isinstance(node.func, ast.Name):
                targets.add(node.func.id)
    return targets


def undeclared_calls(tool: Tool, source: str) -> set[str]:
    """Calls in ``source`` that the tool's ``calls`` do not declare (empty when it is conformant)."""
    declared = {c.split(".")[1] for c in tool.calls}
    return call_targets(source) - declared
