"""Plain-data helpers of the wellplate and screen tools (M3.4).

Nothing here imports the MCP SDK. Snippets import the module as
``from chemotion_api.mcp.data import wellplates``.
"""
import re
from typing import Any

from chemotion_api import Instance
from chemotion_api.elements.screen import Screen
from chemotion_api.elements.wellplate import Wellplate, Well
from chemotion_api.mcp.data.common import plain

_POSITION = re.compile(r"([A-Za-z]{1,2})([0-9]{1,3})")


def position(text: str) -> tuple[int, str]:
    """``'B3'`` as ``(2, 'B')``: the 0-based column and the row letter the wellplate API uses.

    :raises ValueError: if ``text`` is not row letters followed by the 1-based column
    """
    match = _POSITION.fullmatch(text.strip())
    if match is None or int(match.group(2)) < 1:
        raise ValueError(f"{text!r} is not a well position such as 'A1' (row letters, then the column from 1).")
    return int(match.group(2)) - 1, match.group(1).upper()


def _well(plate: Wellplate, text: str) -> Well:
    """The well at ``text`` (``'B3'``).

    :raises ValueError: if ``text`` is no position, or one outside the plate
    """
    x, row = position(text)
    try:
        return plate.well(x, row)
    except IndexError as e:
        raise ValueError(f"{text!r} is outside the wellplate: {e}") from None


def _well_data(well: Well) -> dict[str, Any]:
    sample = well.sample
    return {"position": well.position, "x": well.x, "row": well.row,
            "sample": None if sample is None else {"id": sample.id, "short_label": sample.properties["short_label"],
                                                   "name": sample.properties["name"]},
            "label": well.label, "additive": well.additive, "color_code": well.color_code,
            "readouts": plain(well.readouts)}


def wellplate_data(plate: Wellplate) -> dict[str, Any]:
    """A wellplate as plain data.

    ``id``, ``name``, ``short_label``, ``description``, ``width``, ``height``, ``size``, ``readout_titles``,
    ``attachments`` (``{id, filename}``) and ``wells``: one dict (``position`` such as ``'A1'``, ``x``, ``row``,
    ``sample`` summary or ``None``, ``label``, ``additive``, ``color_code``, ``readouts``) for each well that
    holds a sample, an additive, a colour or a readout value, column by column.
    """
    wells = []
    for x in range(plate.width):
        for row in plate.wells[x]:
            well = plate.well(x, row)
            if not well.is_empty():
                wells.append(_well_data(well))
    attachments = [{"id": a["id"], "filename": a.get("filename")} for a in (plate.attachments or [])]
    return {"id": plate.id, "name": plate.properties["name"], "short_label": plate.short_label,
            "description": plain(plate.properties.get("description")), "width": plate.width,
            "height": plate.height, "size": plate.size, "readout_titles": list(plate.readout_titles),
            "attachments": attachments, "wells": wells}


def assign(instance: Instance, plate: Wellplate, assignments: list[dict[str, Any]]) -> list[str]:
    """Apply well assignments to ``plate`` (the caller saves).

    Each assignment has a ``position`` (``'A1'``) and any of: ``sample_id`` (a split of that sample goes into the
    empty well; the source sample is saved), ``swap_with`` (a position: the samples of both wells exchange, both
    must hold one), ``label``, ``additive``, ``color_code`` (``'#rrggbb'``) and ``readouts`` (list of
    ``{value, unit}`` in the order of the readout titles).

    :return: the positions that were changed
    :raises ValueError: for a position outside the plate, a well that is not empty, or readouts beyond the titles
    """
    done = []
    for item in assignments:
        well = _well(plate, item["position"])
        x, row = well.x, well.row
        if "sample_id" in item:
            if well.sample is not None:
                raise ValueError(f"Well {well.position} already holds a sample; remove it first.")
            well.sample = instance.get_sample(item["sample_id"])
        if "swap_with" in item:
            other = _well(plate, item["swap_with"])
            plate.move_well((x, row), (other.x, other.row))
        for key in ("label", "additive", "color_code"):
            if key in item:
                setattr(well, key, item[key])
        if "readouts" in item:
            well.readouts = item["readouts"]
        done.append(well.position)
    return done


def remove_samples(plate: Wellplate, positions: list[str]) -> list[dict[str, Any]]:
    """Take the samples out of the given wells (the caller saves). Wells that hold none are skipped.

    :return: ``{"position", "sample_id"}`` of each sample taken out
    :raises ValueError: for a position that is not valid
    """
    removed = []
    for text in positions:
        well = _well(plate, text)
        sample = well.sample
        if sample is not None:
            removed.append({"position": well.position, "sample_id": sample.id})
            plate.wells[well.x][well.row] = None
    return removed


def written(plate: Wellplate, **extra: Any) -> dict[str, Any]:
    """The small result of the wellplate write tools: id, short label, name and ``extra``."""
    return {"id": plate.id, "short_label": plate.short_label, "name": plate.properties["name"], **extra}


def edit_screen(screen: Screen, add_wellplate_ids: list[int] | None = None, remove_wellplate_ids: list[int] | None = None,
                add_research_plan_ids: list[int] | None = None, remove_research_plan_ids: list[int] | None = None,
                component_graph: dict[str, Any] | None = None) -> dict[str, Any]:
    """Change what a screen links (the caller saves): the current id lists are read, ids are added (once) and
    removed, and the lists are put back. ``component_graph`` is ``{"nodes": [...], "edges": [...]}`` and replaces
    the graph.

    :return: the new ``wellplate_ids`` and ``research_plan_ids``
    """
    wellplates = [i for i in screen.wellplate_ids if i not in (remove_wellplate_ids or [])]
    wellplates += [i for i in (add_wellplate_ids or []) if i not in wellplates]
    plans = [i for i in screen.research_plan_ids if i not in (remove_research_plan_ids or [])]
    plans += [i for i in (add_research_plan_ids or []) if i not in plans]
    screen.wellplate_ids = wellplates
    screen.research_plan_ids = plans
    if component_graph is not None:
        screen.properties["component_graph_data"] = component_graph
    return {"wellplate_ids": wellplates, "research_plan_ids": plans}
