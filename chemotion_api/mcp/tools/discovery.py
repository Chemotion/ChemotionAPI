"""Operation discovery (M6): ``find_operation``, ``run_read_operation``, ``run_write_operation``.

The three tools work over whatever the registry holds; they list no tool name. ``find_operation``
ranks the registered tools against a plain-language query and returns a snippet that holds the
matches as data. The two ``run_*`` tools return exactly the source the specific tool returns.
"""
import math
import re
from typing import Any

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments, Tool
from chemotion_api.mcp.render import Snippet, lit

DISCOVERY_TOOLS = frozenset({"find_operation", "run_read_operation", "run_write_operation"})

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a an the of to in on at for and or but with without by from as is are be it its this that these those "
    "i me my we you your our can could would should do does did how what which where when who want need "
    "like please one some any all into onto up out new existing so then also just".split())
_NAME_WEIGHT = 3.0
# Plain words a user says for the verbs the tool names use (applied to the query and the tools alike).
_SYNONYMS = {
    "make": "create", "start": "create", "generate": "create", "build": "create",
    "show": "get", "display": "get", "fetch": "get", "view": "get", "see": "get", "read": "get",
    "have": "list", "page": "list",
    "change": "update", "modify": "update", "rename": "update", "edit": "update",
    "take": "remove", "erase": "delete", "drop": "delete",
    "upload": "attach", "store": "save", "load": "import",
    "look": "find", "lookup": "find", "query": "search", "scan": "search",
}


def _stem(word: str) -> str:
    """Fold plurals and the common verb endings so that 'deleting', 'deleted' and 'deletes' agree."""
    if word == "analyses":
        return "analysi"
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith(("sses", "xes", "ches", "shes")):
        word = word[:-2]
    elif word.endswith("ing") and len(word) > 5:
        word = word[:-3]
    elif word.endswith("ed") and len(word) > 4:
        word = word[:-2]
    elif word.endswith("s") and len(word) > 3 and not word.endswith(("ss", "is", "us")):
        word = word[:-1]
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    if word.endswith("is") and len(word) > 3:
        word = word[:-1]
    return word


# Keyed by stem, so that inflected forms ('showing', 'changed', 'making') map like the base word.
_STEM_SYNONYMS = {_stem(word): _stem(target) for word, target in _SYNONYMS.items()}


def _tokens(text: str) -> list[str]:
    stems = (_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOPWORDS)
    return [_STEM_SYNONYMS.get(s, s) for s in stems]


def rank(query: str, tools: list[Tool]) -> list[tuple[float, Tool]]:
    """The tools with a score above 0 for ``query``, best first, ties by name.

    A query word scores its inverse document frequency over ``tools``, three times that when it is
    a word of the tool's name. Deterministic and free of dependencies.
    """
    docs = []
    for tool in tools:
        name_words = set(_tokens(tool.name.replace("_", " ")))
        docs.append((tool, name_words, name_words | set(_tokens(tool.description))))
    n = len(docs)
    scored: list[tuple[float, Tool]] = []
    words = set(_tokens(query))
    df = {w: sum(1 for _, _, all_words in docs if w in all_words) for w in words}
    for tool, name_words, all_words in docs:
        score = 0.0
        for w in words:
            if w in all_words:
                idf = math.log(1 + n / df[w])
                score += idf * (_NAME_WEIGHT if w in name_words else 1.0)
        if score > 0:
            scored.append((score, tool))
    scored.sort(key=lambda s: (-s[0], s[1].name))
    return scored


def render_find_operation(args: dict[str, Any]) -> Snippet:
    """Template of ``find_operation``: the matches as one literal, no call."""
    wanted = args.get("effect")
    candidates = [t for t in catalog.active().values()
                  if t.name not in DISCOVERY_TOOLS and (wanted is None or t.effect == wanted)]
    best = rank(args["query"], candidates)[:args.get("limit", 5)]
    found = [{"name": t.name, "effect": t.effect, "description": t.description, "input_schema": t.input_schema}
             for _, t in best]
    return Snippet("find_operation", "read").assign("result", lit(found))


class _Verbatim(Snippet):
    """A snippet that is already rendered: the source of the delegated tool, unchanged."""

    def __init__(self, source: str) -> None:
        super().__init__("verbatim", "read")
        self._source = source

    def source(self) -> str:
        return self._source


def _delegate(caller: str, effects: tuple[str, ...], args: dict[str, Any]) -> Snippet:
    registry = catalog.active()
    operation = args["operation"]
    valid = sorted(n for n, t in registry.items() if t.effect in effects and n not in DISCOVERY_TOOLS)
    target = registry.get(operation)
    if target is None or target.effect not in effects or operation in DISCOVERY_TOOLS:
        if target is not None and operation not in DISCOVERY_TOOLS:
            other = "run_write_operation" if caller == "run_read_operation" else "run_read_operation"
            why = f"operation {operation!r} is a {target.effect} operation: use {other}"
        else:
            why = f"unknown operation {operation!r}"
        raise InvalidArguments(f"Invalid arguments for {caller}: {why}. Valid operations: {', '.join(valid)}")
    try:
        source = catalog.call(operation, args.get("arguments", {}))
    except InvalidArguments as e:
        detail = str(e).removeprefix(f"Invalid arguments for {operation}: ")
        raise InvalidArguments(f"Invalid arguments for {caller} (operation {operation!r}): {detail}") from e
    return _Verbatim(source)


def render_run_read_operation(args: dict[str, Any]) -> Snippet:
    """Template of ``run_read_operation``: the source of the named read tool."""
    return _delegate("run_read_operation", ("read",), args)


def render_run_write_operation(args: dict[str, Any]) -> Snippet:
    """Template of ``run_write_operation``: the source of the named write or destructive tool."""
    return _delegate("run_write_operation", ("write", "destructive"), args)


def _run_schema(kind: str) -> dict[str, Any]:
    extra = (" For a destructive action put `confirm: true` inside `arguments` when that tool's schema asks "
             "for it." if kind == "write" else "")
    return {
        "type": "object",
        "properties": {
            "operation": {
                "type": "string", "minLength": 1, "maxLength": 100,
                "description": f"Name of a {kind} operation, as `find_operation` returns it in `name`.",
            },
            "arguments": {
                "type": "object",
                "description": ("The arguments of that operation, exactly as its `input_schema` from "
                                f"`find_operation` shows them.{extra}"),
            },
        },
        "required": ["operation"],
        "additionalProperties": False,
    }


TOOLS = [
    Tool(
        name="find_operation",
        description=(
            "Find an operation of the ELN by what it does. Describe the need in plain words (for example "
            "'delete an analysis from a sample'); `result` is a list of the best matches, best first, each "
            "with `name`, `effect` (read, write or destructive), `description` and `input_schema`. Then "
            "call the tool of that name directly, or pass that `name` as `operation` and arguments that fit its "
            "`input_schema` as `arguments` to `run_read_operation` (read) or `run_write_operation` (write, "
            "destructive). Makes no "
            "calls and changes nothing."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 500,
                          "description": "What you want to do, in plain words."},
                "effect": {"type": "string", "enum": ["read", "write", "destructive"],
                           "description": "Only operations of this effect class."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5,
                          "description": "How many matches to return at most (default 5)."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        effect="read",
        work_package="M6.1",
        calls=(),
        render=render_find_operation,
    ),
    Tool(
        name="run_read_operation",
        description=(
            "Run a read operation by its name, with the arguments find_operation shows for it. Workflow: "
            "`find_operation`, then this tool with its `name` as `operation` and arguments that fit its "
            "`input_schema` as `arguments`. "
            "Returns exactly the Python source the specific tool returns for those arguments, so `result` "
            "is what that tool's description says. Refuses a name that is not a registered read operation "
            "and arguments that break its schema. Changes nothing."
        ),
        input_schema=_run_schema("read"),
        effect="read",
        work_package="M6.2",
        calls=(),
        render=render_run_read_operation,
        delegates=True,
    ),
    Tool(
        name="run_write_operation",
        description=(
            "Run a write operation by its name, with the arguments find_operation shows for it. Workflow: "
            "`find_operation`, then this tool with its `name` as `operation` and arguments that fit its "
            "`input_schema` as `arguments`. "
            "Returns exactly the Python source the specific tool returns for those arguments; running "
            "it has that tool's effects (write or destructive, as `find_operation` states). A destructive "
            "action needs `confirm: true` in `arguments` as that tool requires. Refuses a name that is not "
            "a registered write or destructive operation and arguments that break its schema."
        ),
        input_schema=_run_schema("write"),
        effect="destructive",
        work_package="M6.2",
        calls=(),
        render=render_run_write_operation,
        delegates=True,
    ),
]
