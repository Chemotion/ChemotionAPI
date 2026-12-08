"""Plain-data helpers of the variation tools (M3.5). The calculations live in ``chemotion_api.variations``;
they are re-exported here so a snippet imports one module."""
from typing import Any

from chemotion_api.elements.reaction import Reaction
from chemotion_api.variations import add_runs, analyze, design_runs, edit_rows, series_table

__all__ = ["add_runs", "analyze", "design_runs", "edit_rows", "series_table", "design_result", "screen_result",
           "edit_result"]


def design_result(reaction: Reaction, runs: list[dict[str, Any]], design: str) -> dict[str, Any]:
    """The result of ``design_experiments``: ``reaction_id``, ``design``, ``count`` and the ``runs``."""
    return {"reaction_id": reaction.id, "design": design, "count": len(runs), "runs": runs}


def screen_result(reaction: Reaction, ids: list[int]) -> dict[str, Any]:
    """The result of ``create_variation_screen``: the reaction and the ids of the new rows."""
    return {"reaction_id": reaction.id, "row_ids": ids, "rows_total": len(reaction.variations)}


def edit_result(reaction: Reaction, done: dict[str, list[int]]) -> dict[str, Any]:
    """The result of ``edit_variation_rows``: the reaction, the updated and deleted row ids and the rows left."""
    return {"reaction_id": reaction.id, **done, "rows_total": len(reaction.variations)}
