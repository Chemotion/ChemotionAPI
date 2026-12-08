"""Search tools (M2.3): substring, text, advanced field, structure and role-based reaction search."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.search import TEXT_FIELDS
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import BUILTIN, int_id
from chemotion_api.search.advanced import ADVANCED_FIELDS

WORK_PACKAGE = "M2.3"

_MATCH = {"like": "EnumMatch.LIKE", "not_like": "EnumMatch.NOT_LIKE", "exact": "EnumMatch.EXACT",
          "less_than": "EnumMatch.LESS_THAN", "bigger_than": "EnumMatch.BIGGER_THAN"}
_CONNECTOR = {"and": "EnumConnector.AND", "or": "EnumConnector.OR"}

#: The fields of the advanced search per element type, as the keywords of the searchers.
SAMPLE_FIELDS = ["name", "short_label", "external_label", "inventory_label", "cas", "private_note", "description"]
REACTION_FIELDS = ["name", "short_label", "status", "conditions", "reaction_type", "temperature_in_c",
                   "duration_in_sec", "private_note", "description", "observation"]
ADVANCED_TYPES = {"sample": SAMPLE_FIELDS, "reaction": REACTION_FIELDS} | {
    t: list(spec["fields"]) for t, spec in ADVANCED_FIELDS.items()}


def _collection(args: dict[str, Any], key: str = "collection_id") -> str:
    return f"collections.find(root, id={lit(args[key])})" if args.get(key) is not None else "None"


def render_search_elements(args: dict[str, Any]) -> Snippet:
    """Template of ``search_elements``."""
    s = Snippet("search_elements", "read").add_import("chemotion_api.mcp.data", "collections", "search")
    if "code" in args:
        return s.assign("result", f"search.find_code(instance, {lit(args['code'])})")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", _collection(args))
    types = lit(args["types"]) if args.get("types") else "None"
    return s.assign("result", f"search.search_elements(instance, {lit(args['text'])}, collection, {types}, "
                              f"{lit(args.get('per_page', 15))})")


def render_search_text(args: dict[str, Any]) -> Snippet:
    """Template of ``search_text``."""
    s = Snippet("search_text", "read").add_import("chemotion_api.mcp.data", "search")
    types = args.get("types") or ["sample", "reaction"]
    fields = lit(args["fields"]) if args.get("fields") else "None"
    return s.assign("result", f"search.search_text(instance, {lit(args['text'])}, {lit(args['collection_id'])}, "
                              f"{lit(types)}, {fields}, {lit(args.get('limit', 25))})")


def render_search_advanced(args: dict[str, Any]) -> Snippet:
    """Template of ``search_advanced``."""
    kind = args["type"]
    s = (Snippet("search_advanced", "read").add_import("chemotion_api.mcp.data", "search")
         .add_import("chemotion_api.search.utils", "EnumConnector", "EnumMatch"))
    factory = {"sample": "instance.search_sample()", "reaction": "instance.search_reaction()"}.get(
        kind, f"instance.search_advanced({lit(kind)})")
    s.assign("searcher", factory)
    s.add(f"searcher.in_collection({lit(args['collection_id'])})", f"searcher.find_max({lit(args.get('limit', 15))})")
    for cond in args["conditions"]:
        # the keyword is a name of the fixed field table of the type (checked by the schema)
        s.add(f"searcher.add_search_condition({_MATCH[cond.get('match', 'like')]}, "
              f"{_CONNECTOR[cond.get('connector', 'and')]}, **{{{lit(cond['field'])}: {lit(cond['value'])}}})")
    s.assign("found", "searcher.request()")
    return s.assign("result", "search.advanced_hits(searcher, found)")


def render_search_structure(args: dict[str, Any]) -> Snippet:
    """Template of ``search_structure``."""
    s = Snippet("search_structure", "read").add_import("chemotion_api.mcp.data", "search")
    s.assign("searcher", "instance.search_structure()")
    if args["mode"] == "similar":
        s.add(f"searcher.similar({lit(args['structure'])}, threshold={lit(args.get('threshold', 0.7))})")
    else:
        s.add(f"searcher.substructure({lit(args['structure'])})")
    if args.get("collection_id") is not None:
        s.add(f"searcher.in_collection({lit(args['collection_id'])})")
    s.add(f"searcher.find_max({lit(args.get('limit', 50))})")
    return s.assign("result", "search.structure_hits(searcher.request())")


def render_find_similar_reactions(args: dict[str, Any]) -> Snippet:
    """Template of ``find_similar_reactions``."""
    s = Snippet("find_similar_reactions", "read").add_import("chemotion_api.mcp.data", "collections", "search")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", _collection(args))
    s.assign("reactions", f"instance.find_reactions_by_structure({lit(args['structure'])}, "
                          f"role={lit(args.get('role', 'any'))}, mode={lit(args.get('mode', 'substructure'))}, "
                          f"threshold={lit(args.get('threshold', 0.7))}, collection=collection, "
                          f"limit={lit(args.get('limit', 50))})")
    return s.assign("result", "search.reaction_hits(reactions)")


def _condition_schema() -> dict[str, Any]:
    all_fields = sorted({f for fields in ADVANCED_TYPES.values() for f in fields})
    return {
        "type": "object", "additionalProperties": False, "required": ["field", "value"],
        "properties": {
            "field": {"enum": all_fields, "description": "Field to compare; the allowed ones depend on `type`."},
            "match": {"enum": list(_MATCH), "default": "like",
                      "description": "like and not_like are case-insensitive substring tests; exact is equality; "
                                     "less_than and bigger_than compare numbers (temperature, duration)."},
            "value": {"type": "string", "minLength": 1, "maxLength": 500, "description": "Value to compare with."},
            "connector": {"enum": list(_CONNECTOR), "default": "and",
                          "description": "How this condition joins the ones before it (ignored for the first)."},
        },
    }


def _types_filter() -> dict[str, Any]:
    return {"type": "array", "items": {"enum": BUILTIN}, "uniqueItems": True, "maxItems": 8,
            "description": "Only these element types."}


_STRUCTURE = {"type": "string", "minLength": 1, "maxLength": 20000,
              "description": "A SMILES string or a molfile."}

TOOLS = [
    Tool(
        name="search_elements",
        description=(
            "Find records by a case-insensitive substring, or one record by the digits of its scanned bar or QR "
            "code. With `text`, `result` is `{type: {total, items: [{id, short_label, name}]}}` for every type "
            "with matches; the ELN also returns the records associated with a match (the reactions and wellplates "
            "of a matching sample). The ELN's text index is approximate: it can also return near matches. With `code`, `result` is `{code, source, source_id, record}` where `record` is "
            "`{type, id, name, short_label}` (null for an analysis code). Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "minLength": 1, "maxLength": 200, "description": "Substring to find."},
                "code": {"type": "string", "pattern": r"^\d{6,40}$",
                         "description": "Digits of a bar or QR code (6 digits, or 8 and more for a prefix)."},
                "collection_id": int_id("Search only this collection; default 'All'."),
                "types": _types_filter(),
                "per_page": {"type": "integer", "minimum": 1, "maximum": 100, "default": 15,
                             "description": "Most records per type."},
            },
            "additionalProperties": False,
            "oneOf": [{"required": ["text"]}, {"required": ["code"]}],
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("search.find_code", "search.search_elements", "Instance.get_root_collection", "collections.find", "Instance.search_elements",
               "Instance.find_by_code"),
        render=render_search_elements,
    ),
    Tool(
        name="search_text",
        description=(
            "Find samples and reactions whose text fields (names, labels, descriptions, private notes, conditions) "
            "contain a phrase, and say which field matched. `result` is `{hits: [{type, id, short_label, name, "
            "matched_fields}], not_searched}`; `not_searched` names fields the collection's detail level does not "
            "allow. Case-insensitive substring; one ELN search per field. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "minLength": 1, "maxLength": 200, "description": "Phrase to find."},
                "collection_id": int_id("Collection to search (the id of 'All' searches everything)."),
                "types": {"type": "array", "items": {"enum": ["sample", "reaction"]}, "uniqueItems": True,
                          "minItems": 1, "description": "sample, reaction or both (default both)."},
                "fields": {"type": "array", "uniqueItems": True, "minItems": 1,
                           "items": {"enum": sorted({f for v in TEXT_FIELDS.values() for f in v})},
                           "description": "Only these fields (default all text fields of the types)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25,
                          "description": "Most hits per field."},
            },
            "required": ["text", "collection_id"],
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("search.search_text", "Instance.search_sample", "Instance.search_reaction"),
        render=render_search_text,
    ),
    Tool(
        name="search_advanced",
        description=(
            "Find records in one collection by field criteria with the ELN's advanced search. `result` is "
            "`{total, items: [{id, short_label, name}]}` with at most `limit` items. Types and their fields: "
            + "; ".join(f"{t}: {', '.join(f)}" for t, f in ADVANCED_TYPES.items())
            + ". Conditions are joined left to right with their `connector`. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Collection to search (the id of 'All' searches everything)."),
                "type": {"enum": list(ADVANCED_TYPES), "description": "Element type to find."},
                "conditions": {"type": "array", "minItems": 1, "maxItems": 10, "items": _condition_schema(),
                               "description": "The criteria."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 15,
                          "description": "Most records returned."},
            },
            "required": ["collection_id", "type", "conditions"],
            "additionalProperties": False,
            "allOf": [{"if": {"properties": {"type": {"const": t}}, "required": ["type"]},
                       "then": {"properties": {"conditions": {"items": {"properties": {"field": {"enum": f}}}}}}}
                      for t, f in ADVANCED_TYPES.items()],
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("Instance.search_sample", "Instance.search_reaction", "Instance.search_advanced",
               "SearchHelperBase.in_collection", "SearchHelperBase.find_max",
               "SearchHelperBase.add_search_condition", "SearchHelperBase.request", "search.advanced_hits"),
        render=render_search_advanced,
    ),
    Tool(
        name="search_structure",
        description=(
            "Find samples by chemical structure. `result` is `{type: {total, items: [{id, short_label, name}]}}` "
            "for every type with matches (the matching samples, and the reactions, wellplates, screens and "
            "research plans associated with them). `total` counts all matches, `items` at most `limit`. A SMILES "
            "is turned into a molfile through the ELN's molecule service, which registers the molecule there "
            "like drawing it in the editor; no sample is created."),
        input_schema={
            "type": "object",
            "properties": {
                "structure": _STRUCTURE,
                "mode": {"enum": ["substructure", "similar"],
                         "description": "substructure: contains the structure; similar: Tanimoto similarity."},
                "threshold": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7,
                              "description": "similar only: minimum Tanimoto similarity."},
                "collection_id": int_id("Search only this collection; default 'All'."),
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50,
                          "description": "Most records returned per type."},
            },
            "required": ["structure", "mode"],
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("Instance.search_structure", "StructureSearcher.substructure", "StructureSearcher.similar",
               "StructureSearcher.in_collection", "StructureSearcher.find_max", "StructureSearcher.request",
               "search.structure_hits"),
        render=render_search_structure,
    ),
    Tool(
        name="find_similar_reactions",
        description=(
            "Find the user's reactions in which a structure (SMILES) occurs as product, starting material, "
            "reactant or any of these, using the ELN structure search (e.g. which reactions make, or use, a "
            "given product). `result` is `[{id, short_label, name, "
            "status, matched_roles}]`. The ELN returns every reaction that uses a matching sample in any role; "
            "the role filter is applied by loading each of those reactions, so a wide search takes a request per "
            "reaction. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "structure": _STRUCTURE,
                "role": {"enum": ["any", "product", "starting_material", "reactant"], "default": "any",
                         "description": "Role of the matching molecule in the reaction."},
                "mode": {"enum": ["substructure", "similar"], "default": "substructure",
                         "description": "substructure or Tanimoto similarity."},
                "threshold": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.7,
                              "description": "similar only: minimum Tanimoto similarity."},
                "collection_id": int_id("Search only this collection; default 'All'."),
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 50,
                          "description": "Most records asked from the ELN."},
            },
            "required": ["structure"],
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find", "Instance.find_reactions_by_structure", "search.reaction_hits"),
        render=render_find_similar_reactions,
    ),
]
