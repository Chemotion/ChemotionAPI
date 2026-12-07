"""LabIMotion template tools (M5.1): list the element, segment and dataset klasses."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.render import Snippet, lit

WORK_PACKAGE = "M5.1"


def render_list_element_klasses(args: dict[str, Any]) -> Snippet:
    """Template of ``list_element_klasses``."""
    opts = [f"{lit(args.get('kind', 'element'))}", f"active_only={lit(args.get('active_only', True))}",
            f"generic_only={lit(args.get('generic_only', False))}"]
    if args.get("match"):
        opts.append(f"match={lit(args['match'])}")
    if args.get("with_layers"):
        opts.append("with_layers=True")
    return (Snippet("list_element_klasses", "read").add_import("chemotion_api.mcp.data", "labimotion")
            .assign("result", f"labimotion.klass_rows(instance, {', '.join(opts)})"))


TOOLS = [
    Tool(
        name="list_element_klasses",
        description=(
            "List the generic element types (LabIMotion klasses), segment klasses or dataset klasses you may read. "
            "`result` is a list sorted by label of `{kind, id, name, label, klass_prefix, icon_name, desc, version, "
            "identifier, uuid, is_active, is_generic, released}`; `name` is the type name to pass as `type` to "
            "element tools (element klasses only; segments and datasets are found by `label`), `klass_prefix` the "
            "prefix of the short labels, `version` the released version, `released` whether the template has a "
            "released version at all (a never-released draft has none) and `is_generic` false for the ELN's "
            "built-in types (sample, reaction, ...), which have no layers. Segment rows add `element_klass` (the "
            "element type they attach to), dataset rows `ols_term_id` (their ontology term). With `with_layers` "
            "each row adds `layers`: `[{key, label, position, cols, fields: [{field, label, type, required}]}]` of "
            "the template as it is now (the draft). Deactivated klasses are left out unless `active_only` is "
            "false. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "kind": {"enum": ["element", "segment", "dataset"], "default": "element",
                         "description": "Which templates: generic element types, segment klasses or dataset klasses."},
                "active_only": {"type": "boolean", "default": True,
                                "description": "Leave out deactivated klasses."},
                "generic_only": {"type": "boolean", "default": False,
                                 "description": "Leave out the built-in element types (kind element only)."},
                "match": {"type": "string", "minLength": 1, "maxLength": 100,
                          "description": "Only klasses whose name, label or description contains this text "
                                         "(case ignored)."},
                "with_layers": {"type": "boolean", "default": False,
                                "description": "Add the layers and a summary of each field of every klass."},
            },
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("labimotion.klass_rows", "Instance.generic_manager", "GenericManager.load_all_elements",
               "GenericManager.load_all_segments", "GenericManager.load_all_datasets"),
        render=render_list_element_klasses,
    ),
]
