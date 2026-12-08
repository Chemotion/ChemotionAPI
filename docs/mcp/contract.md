# MCP server: snippet and tool contract

This is the contract every tool of the `chemotion_api` MCP server follows (roadmap M0.6). The
roadmap is [`MCP_MILESTONES.md`](../../MCP_MILESTONES.md); the tool-to-client mapping is
[`inventory.md`](inventory.md); the required tool names are [`min_tools.json`](min_tools.json).

## What a tool does

A tool takes JSON arguments and returns **one text content block holding Python source**. The
server validates the arguments and renders the source. It never runs the source, imports or
evaluates user input, contacts the ELN, or opens a file a snippet names. Connection and login are
the caller's: the caller runs each snippet in a scope where `instance` is an authenticated
`chemotion_api.Instance`. A snippet's effects happen when the caller runs it.

Invalid arguments give an MCP error result (`isError: true`) whose text names the argument and the
rule it broke. Nothing else is an error at render time.

## Package layout

```
chemotion_api/mcp/
  __init__.py        # nothing that imports the MCP SDK
  render.py          # literal encoding and the Snippet builder (no MCP SDK)
  data/              # helpers snippets call to build `result` (no MCP SDK): common.py + one module per area
  catalog.py         # Tool, the registry, argument validation (no MCP SDK)
  tools/             # one module per area; each defines TOOLS: list[Tool]
  server.py          # the stdio server (the only module that imports the `mcp` SDK)
```

`chemotion_api/mcp/tools/*.py` modules are discovered automatically (`pkgutil`), so a new module
needs no edit elsewhere. Importing `chemotion_api` or `chemotion_api.mcp.catalog` must work without
the `mcp` extra; only `server.py` imports the SDK, and the `chemotion_api mcp` command says to
install `chemotion-api[mcp]` when it is missing.

## A tool

```python
Tool(
    name="get_reaction",                      # the exact name from min_tools.json
    description="…",                          # what it does, what `result` holds, its effects
    input_schema={…},                         # JSON Schema (draft 2020-12), additionalProperties: false
    effect="read",                            # "read" | "write" | "destructive"
    work_package="M3.2",
    calls=("Instance.get_reaction",),         # every client call target the snippet can contain
    render=render_get_reaction,               # (validated args: dict) -> Snippet
)
```

- **Schemas** are closed (`additionalProperties: false`), give every property a `description`,
  bound arrays (`maxItems`) and use `enum` for operation selectors (`action: "add" | "change" |
  "delete"`). Ids are integers `>= 1`, except vessel and vessel template ids, which are UUID
  strings (`format: uuid`).
- **`effect`**: `read` changes nothing in the ELN. `write` changes records. `destructive` deletes,
  removes, transfers, or changes something the web UI cannot undo. A tool's class is that of its
  worst action. A destructive tool has an input `confirm` with `const: true`, required for every
  destructive action: at the top level when all its actions are destructive, else through
  `if`/`then` on the action selector. A call without it fails validation. The one exception is
  `run_write_operation`: it is `destructive` in the catalog (its worst case) but takes `confirm`
  optionally and passes it to the delegated tool, whose own rule decides (inventory Q12).
- **`calls`** lists the receivers and methods as `Class.method` of `chemotion_api`, and helper
  functions of `chemotion_api/mcp/data/<module>.py` or of a module of `chemotion_api` itself as
  `<module>.function` (e.g. `common.plain`, `imports.preview_sample_file`). The tests check each against the
  real signatures on the same commit (M7.2). `calls` may be empty for a tool whose snippet calls
  nothing (`find_operation` returns its data as a literal). A tool with `delegates=True`
  (`run_read_operation`, `run_write_operation`) is checked against the `calls` of the tool it
  delegates to.
- **`extended`**: an extended tool (M8) is in the registry but offered, listed and callable only
  when the server runs as `chemotion_api mcp --extended`.
- **Description**: one or two sentences from `min_tools.json`, then what `result` holds and, for
  write and destructive tools, the effect. Descriptions in `min_tools.json` are the source; a tool
  may add to them but not contradict them. A tool that writes in several calls says that a failure
  part-way leaves what was already written.

## A snippet

```python
# chemotion_api 402.1.0-rc.1 · get_reaction (read)
result = instance.get_reaction(42)
```

```python
# chemotion_api 402.1.0-rc.1 · delete_analysis (destructive)
# Effect: deletes analysis 7 of sample 12, with its datasets and files.
sample = instance.get_sample(12)
…
result = …
```

- **Header**: the first line names the client version the server belongs to, the tool and its
  effect class. A destructive snippet's second line starts with `# Effect:` and states what it
  deletes or changes, with the ids. A snippet does not check the client version at run time.
- **Names**: `instance` is given. The snippet stores its value in `result` (also `None` when there
  is nothing to return). Several values go into `result` as a dict with named keys. Other names
  are only local helpers.
- **Imports**: only from `chemotion_api` or the standard library, only those the catalog's
  templates name, placed after the header.
- **Effects are explicit**: every save, delete or transfer is a visible call; nothing happens
  through a property setter the reader could miss without a following `save()`.
- **Values**: a read tool's `result` is plain JSON-compatible data (dict, list, str, number, bool,
  None; the one exception is file content a tool returns as bytes, see Files), built with the helpers of `chemotion_api/mcp/data/` (no SDK import), so the caller can
  print or serialise it. A write tool's `result` is a small dict naming what it wrote (ids, short
  labels). Helper functions are call targets like client methods (`common.element_summary`).
- **Files**: a path argument is a path in the caller's Python environment. Tools that produce files
  write them to a path argument, or return bytes in `result`; each such tool says which.

## Rendering user data

User values reach the source only as Python literals, through `render.lit()`:

- Accepted types are the JSON ones: `str`, `int`, `float` (finite), `bool`, `None`, `list`, `dict`
  with `str` keys. Anything else is refused, and so is an `int` too long for `repr`
  (`sys.get_int_max_str_digits()`): both give the invalid-argument error, not an exception.
- `lit()` encodes with `repr` and checks that `ast.literal_eval` of the result equals the value.
- Identifiers, attribute names, imports and call targets come only from the tool's template, never
  from arguments. Where an argument picks a field or a type, the template maps it through a fixed
  table (an `enum` in the schema) to the source text.
- Every rendered snippet is checked with `ast.parse`, and the tests check that every call target in
  it is one the tool declares in `calls`.

## Tests

- Offline (`tests/unit/test_mcp_*.py`, run by `just test`): schema validation, deterministic
  output, hostile strings staying inside one literal, `ast.parse`, declared call targets, the
  destructive `confirm`, and that the tool list equals `min_tools.json` minus the tools M0.4 leaves
  out of this client line (from M7 on).
- Live (`tests/test_mcp_*.py`, `integration` through the `instance_with_collection` fixtures):
  the rendered snippet is run with `exec(source, {"instance": instance})` against the seeded test
  stack and its `result` and effects are checked. Tests create their data in their own collection.
