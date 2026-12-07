"""Reaction tools. M1.3 slice: ``get_reaction``; M3.2 owns the full set."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit


def render_get_reaction(args: dict[str, Any]) -> Snippet:
    """Template of ``get_reaction``."""
    return Snippet("get_reaction", "read").assign("result", f"instance.get_reaction({lit(args['id'])})")


TOOLS = [
    Tool(
        name="get_reaction",
        description=(
            "Get one reaction by id: all its fields and its materials with roles, equivalents and molecule "
            "data. `result` is a chemotion_api Reaction object (attributes such as `id`, `name`, "
            "`short_label`, `properties`, `starting_materials`, `reactants`, `products`, `solvents`). "
            "Changes nothing."
        ),
        input_schema={
            "type": "object",
            "properties": {"id": {"type": "integer", "minimum": 1, "description": "Id of the reaction."}},
            "required": ["id"],
            "additionalProperties": False,
        },
        effect="read",
        work_package="M1.3",
        calls=("Instance.get_reaction",),
        render=render_get_reaction,
    ),
]
