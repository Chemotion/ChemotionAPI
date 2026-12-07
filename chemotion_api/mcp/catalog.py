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
    # A meta tool that returns the source of another tool (run_read_operation, run_write_operation):
    # its ``calls`` are those of the delegated tool, and it is exempt from the ``confirm`` rule
    # because the delegated tool's own schema decides whether ``confirm`` is required.
    delegates: bool = False
    # A tool beyond the minimum list (docs/mcp/min_tools.json): listed and callable only when the
    # server runs with extended tools (`chemotion_api mcp --extended`, :func:`set_extended`).
    extended: bool = False


def check_tool(tool: Tool) -> None:
    """Enforce the registration rules.

    :raises ValueError: if the tool breaks one (bad name or effect, malformed or open schema, a
        property without description, a destructive tool without a required ``confirm`` that is
        ``const: true`` (a delegating tool is exempt), a ``calls`` entry that is not
        ``Class.method``; ``calls`` may be empty for a snippet that calls nothing)
    """
    n = tool.name
    if not n.isidentifier():
        raise ValueError(f"tool name {n!r} is not an identifier")
    if tool.effect not in EFFECTS:
        raise ValueError(f"{n}: unknown effect {tool.effect!r}")
    if not tool.description.strip():
        raise ValueError(f"{n}: empty description")
    if not all(_CALL.fullmatch(c) for c in tool.calls):
        raise ValueError(f"{n}: calls must be a tuple of 'Class.method' (empty if the snippet calls nothing)")
    if tool.delegates and tool.calls:
        raise ValueError(f"{n}: a delegating tool declares no calls of its own")
    schema = tool.input_schema
    Draft202012Validator.check_schema(schema)
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise ValueError(f"{n}: the input schema must be an object with additionalProperties: false")
    props = schema.get("properties", {})
    for p, spec in props.items():
        if not isinstance(spec, dict) or not spec.get("description"):
            raise ValueError(f"{n}: property {p!r} has no description")
    if tool.effect == "destructive" and not tool.delegates:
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


_extended = False


def set_extended(on: bool) -> None:
    """Offer the extended tools too (process-wide; the server sets it from ``--extended``)."""
    global _extended
    _extended = bool(on)


def active() -> dict[str, Tool]:
    """The tools the server offers: the minimum tools, plus the extended ones after ``set_extended(True)``."""
    return {n: t for n, t in registry().items() if _extended or not t.extended}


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

    :raises UnknownTool: if ``name`` is not one of the offered tools (:func:`active`)
    :raises InvalidArguments: if the arguments break the schema
    """
    tool = active().get(name)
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


_HEADER_TOOL = re.compile(r"# chemotion_api \S+ · (\w+) \(")


def declared_calls_for(name: str, arguments: dict[str, Any] | None = None) -> set[str]:
    """The call names (the method part of ``calls``) that rendering tool ``name`` may produce.

    For a delegating tool this is the set of the delegated tool's ``calls`` for ``arguments``;
    the delegated tool is named by ``arguments['operation']``.

    :raises UnknownTool: if ``name`` or the delegated operation is not registered
    """
    reg = registry()
    tool = reg.get(name)
    if tool is None:
        raise UnknownTool(f"Unknown tool {name!r}")
    if tool.delegates:
        operation = (arguments or {}).get("operation")
        target = reg.get(operation) if isinstance(operation, str) else None
        if target is None or target.delegates:  # a runner cannot run a runner
            raise UnknownTool(f"Unknown operation {operation!r}")
        return declared_calls_for(target.name)
    return {c.split(".")[1] for c in tool.calls}


def undeclared_calls(tool: Tool, source: str) -> set[str]:
    """Calls in ``source`` that the tool's ``calls`` do not declare (empty when it is conformant).

    A delegating tool's source is the delegated tool's, so it is checked against the ``calls`` of
    the tool its header names (a source without a known header declares nothing, so all its calls
    are undeclared).
    """
    if tool.delegates:
        match = _HEADER_TOOL.match(source)
        target = registry().get(match.group(1)) if match else None
        declared = {c.split(".")[1] for c in target.calls} if target and not target.delegates else set()
    else:
        declared = {c.split(".")[1] for c in tool.calls}
    return call_targets(source) - declared
