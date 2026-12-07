"""Plain-data helpers of the research plan tools (M3.3).

Nothing here imports the MCP SDK. Snippets import the module as
``from chemotion_api.mcp.data import research_plans``.
"""
from typing import Any, cast

from chemotion_api import Instance
from chemotion_api.elements.research_plan import ResearchPlan, Table
from chemotion_api.mcp.data.common import element_summary, plain


def _text(entry: Any) -> str:
    return "".join(op.get("insert", "") for op in entry["value"]["ops"] if isinstance(op.get("insert"), str))


def _linked(value: Any) -> Any:
    if isinstance(value, dict):          # a link that could not be loaded
        return plain(value)
    return None if value is None else element_summary(value)


def body_entry(index: int, entry: dict[str, Any]) -> dict[str, Any]:
    """One body entry as plain data: ``index``, ``id``, ``type`` and by type ``text`` (richtext),
    ``columns`` ``[{id, label}]`` and ``rows`` (each ``{column id: value}``) (table), ``file_name`` (image),
    ``sample`` / ``reaction`` (the linked record's summary) or ``value`` (ketcher)."""
    kind = entry["type"]
    out: dict[str, Any] = {"index": index, "id": entry["id"], "type": kind}
    if kind == "richtext":
        out["text"] = _text(entry)
    elif kind == "table":
        value = entry["value"]
        out["columns"] = [{"id": c["field"], "label": c["headerName"]} for c in value["columns"]]
        out["rows"] = plain(value["rows"])
    elif kind == "image":
        value = entry["value"] or {}
        out["file_name"] = value.get("filename") or value.get("file_name")
    elif kind in ("sample", "reaction"):
        out[kind] = _linked(entry["value"])
    else:
        out["value"] = plain(entry["value"])
    return out


def plan_data(plan: ResearchPlan) -> dict[str, Any]:
    """A research plan as plain data: ``id``, ``name``, ``short_label``, ``body`` (see :func:`body_entry`)
    and ``metadata`` (the publication metadata dict, or ``None``)."""
    return {"id": plan.id, "name": plan.name, "short_label": plan.short_label,
            "body": [body_entry(i, e) for i, e in enumerate(plan.body)], "metadata": plan.metadata()}


def add_entry(instance: Instance, plan: ResearchPlan, spec: dict[str, Any], at_idx: int | None = None) -> None:
    """Add one body entry described by ``spec`` (no save): ``{"type": "richtext", "text"}``,
    ``{"type": "table", "columns": [labels], "rows": [[values]]}``, ``{"type": "image", "path"}`` (a file in the
    caller's environment), ``{"type": "sample", "sample_id"}`` or ``{"type": "reaction", "reaction_id"}``."""
    kind = spec["type"]
    if kind == "richtext":
        plan.add_richtext(spec.get("text", ""), at_idx)
    elif kind == "table":
        table = plan.add_table(at_idx)
        if spec.get("columns"):
            table.add_columns(*spec["columns"])
        for row in spec.get("rows", []):
            table.add_row(*row)
    elif kind == "image":
        plan.add_image(spec["path"], at_idx)
    elif kind == "sample":
        plan.add_sample(instance.get_sample(spec["sample_id"]), at_idx)
    elif kind == "reaction":
        plan.add_reaction(instance.get_reaction(spec["reaction_id"]), at_idx)
    else:
        raise ValueError(f"Unknown body entry type {kind!r}.")


def _table(plan: ResearchPlan, index: int) -> Table:
    entry = plan.body[index]
    if entry["type"] != "table":
        raise ValueError(f"Body entry {index} is {entry['type']}, not a table.")
    return cast(Table, entry)


def apply_step(instance: Instance, plan: ResearchPlan, step: dict[str, Any]) -> str:
    """Apply one editing step to the plan (no save); returns what was done.

    ``op`` is one of ``add_entry`` (``entry`` as for :func:`add_entry`, optional ``at_idx``), ``set_text``
    (``index``, ``text``), ``remove`` (``index``), ``move`` (``from_index``, ``to_index``), ``table_add_columns``
    (``index``, ``labels``), ``table_remove_column`` (``index``, ``column``: id or label), ``table_add_row``
    (``index``, ``values``), ``table_set_entry`` (``index``, ``row``, ``column``: id or label, ``value``),
    ``table_remove_row`` (``index``, ``row``).

    :raises ValueError: for an unknown op, an index of the wrong entry type, or an unknown column
    :raises IndexError: for a position outside the body or table
    """
    op = step["op"]
    if op == "add_entry":
        add_entry(instance, plan, step["entry"], step.get("at_idx"))
    elif op == "set_text":
        plan.set_richtext(step["index"], step["text"])
    elif op == "remove":
        plan.remove_entry(step["index"])
    elif op == "move":
        plan.move_entry(step["from_index"], step["to_index"])
    elif op == "table_add_columns":
        _table(plan, step["index"]).add_columns(*step["labels"])
    elif op == "table_add_row":
        _table(plan, step["index"]).add_row(*step["values"])
    elif op == "table_remove_row":
        _table(plan, step["index"]).remove_row(step["row"])
    elif op in ("table_remove_column", "table_set_entry"):
        table = _table(plan, step["index"])
        ids = {c["field"] for c in table["value"]["columns"]}
        column = step["column"] if step["column"] in ids else table.column_id_by_label(step["column"])
        if op == "table_remove_column":
            table.remove_column(column)
        else:
            table.set_entry(step["row"], column, step["value"])
    else:
        raise ValueError(f"Unknown step {op!r}.")
    return op


def written(plan: ResearchPlan, **extra: Any) -> dict[str, Any]:
    """The small result of the write tools: id, short label, name and the number of body entries."""
    return {"id": plan.id, "short_label": plan.short_label, "name": plan.name, "entries": len(plan.body), **extra}
