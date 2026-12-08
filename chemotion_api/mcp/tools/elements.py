"""Record tools (M2.2): list, read, create, update and split records of the element types."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.elements import BUILTIN_TYPES
from chemotion_api.mcp.render import Snippet, lit

WORK_PACKAGE = "M2.2"

#: The built-in types plus the two kinds the tools name separately.
BUILTIN = list(BUILTIN_TYPES)
UUID = {"type": "string", "minLength": 1, "maxLength": 64}


def int_id(description: str) -> dict[str, Any]:
    """Schema of a database id."""
    return {"type": "integer", "minimum": 1, "description": description}


def generic_name_prop() -> dict[str, Any]:
    """Schema of the klass name that selects a generic element template."""
    return {"type": "string", "pattern": r"^\w{1,60}$",
            "description": "Klass name of the generic element template (e.g. 'wrk'); required when type is 'generic'."}


def needs_generic_name(path: list[str] | None = None) -> dict[str, Any]:
    """``if type == generic then generic_name is required`` (nested under ``path`` for array items)."""
    cond = {"properties": {"type": {"const": "generic"}}, "required": ["type"]}
    return {"if": cond, "then": {"required": ["generic_name"]}}


def record_ref_schema(types: list[str], description: str) -> dict[str, Any]:
    """Schema of one ``{type, id[, generic_name]}`` record reference."""
    return {
        "type": "object", "description": description, "additionalProperties": False,
        "properties": {
            "type": {"enum": types, "description": "Element type."},
            "id": int_id("Database id of the record."),
            "generic_name": generic_name_prop(),
        },
        "required": ["type", "id"],
        "allOf": [needs_generic_name()],
    }


def _generic_name(args: dict[str, Any]) -> str:
    return f", generic_name={lit(args['generic_name'])}" if args.get("generic_name") else ""


def render_list_elements(args: dict[str, Any]) -> Snippet:
    """Template of ``list_elements``."""
    s = Snippet("list_elements", "read").add_import("chemotion_api.mcp.data", "collections", "elements")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find(root, id={lit(args['collection_id'])})")
    options = [f"page={lit(args.get('page', 1))}", f"per_page={lit(args.get('per_page', 25))}"]
    for key in ("generic_name", "updated_from", "updated_to"):
        if args.get(key) is not None:
            options.append(f"{key}={lit(args[key])}")
    if args.get("product_only"):
        options.append("product_only=True")
    s.assign("result", f"elements.list_elements(collection, {lit(args['type'])}, {', '.join(options)})")
    return s


def render_get_elements(args: dict[str, Any]) -> Snippet:
    """Template of ``get_elements``."""
    s = Snippet("get_elements", "read").add_import("chemotion_api.mcp.data", "elements")
    records = lit([{"type": args["type"], "id": i} | ({"generic_name": args["generic_name"]}
                                                      if args.get("generic_name") else {}) for i in args["ids"]])
    s.assign("records", f"elements.get_many(instance, {records})")
    fields = f", fields={lit(args['fields'])}" if args.get("fields") else ""
    s.assign("result", f"[elements.read(record{fields}) for record in records]")
    return s


#: ``new_*`` creators that take no arguments, by type.
_PLAIN_CREATORS = {"wellplate": "new_wellplate", "screen": "new_screen", "research_plan": "new_research_plan",
                   "device_description": "new_device_description"}


def render_create_elements(args: dict[str, Any]) -> Snippet:
    """Template of ``create_elements``."""
    kind, fields = args["type"], args.get("fields") or {}
    s = Snippet("create_elements", "write").add_import("chemotion_api.mcp.data", "collections", "elements")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find_own(root, id={lit(args['collection_id'])})")
    if kind == "vessel":
        s.assign("record", f"elements.create_vessel(collection, {lit(args['template_id'])}, {lit(fields)})")
        s.assign("result", "elements.written(record)")
        return s
    if kind in _PLAIN_CREATORS:
        s.assign("record", f"collection.{_PLAIN_CREATORS[kind]}()")
    elif kind == "cell_line":
        s.assign("record", f"collection.new_cell_line({lit(args['material_name'])}, {lit(args['source'])})")
    elif kind == "sequence_based_macromolecule_sample":
        s.assign("record", f"collection.new_sbmm_sample({lit(args['uniprot'])})")
    else:
        s.assign("record", f"collection.new_generic({lit(args['klass'])})")
    s.add(f"elements.set_fields(record, {lit(fields)})", "record.save()")
    s.assign("result", "elements.written(record)")
    return s


def render_update_records(args: dict[str, Any]) -> Snippet:
    """Template of ``update_records``."""
    s = Snippet("update_records", "write").add_import("chemotion_api.mcp.data", "elements")
    s.assign("saved", "[]")
    s.add(f"for update in {lit(args['updates'])}:")
    s.add(f"    record = elements.get(instance, {lit(args['type'])}, update['id']{_generic_name(args)})")
    s.add("    elements.set_fields(record, update['fields'])", "    record.save()", "    saved += [record.id]")
    s.assign("result", "{'type': " + lit(args["type"]) + ", 'saved': saved}")
    return s


#: The ``Collection`` split method of each splittable type.
_SPLITTERS = {"sample": "split_samples", "wellplate": "split_wellplates",
              "device_description": "split_device_descriptions",
              "sequence_based_macromolecule_sample": "split_sbmm_samples", "cell_line": "split_cell_lines",
              "generic": "split_generic_elements"}


def render_split_elements(args: dict[str, Any]) -> Snippet:
    """Template of ``split_elements``."""
    s = Snippet("split_elements", "write").add_import("chemotion_api.mcp.data", "collections", "elements")
    s.assign("root", "instance.get_root_collection()")
    s.assign("collection", f"collections.find_own(root, id={lit(args['collection_id'])})")
    records = lit([{"type": args["type"], "id": i} | ({"generic_name": args["generic_name"]}
                                                      if args.get("generic_name") else {}) for i in args["ids"]])
    s.assign("records", f"elements.get_many(instance, {records})")
    s.assign("created", f"collection.{_SPLITTERS[args['type']]}(*records)")
    s.assign("result", "elements.summaries(created)")
    return s


_TYPE_DESC = ("Element type: one of the built-in types, 'vessel' (ids are UUID strings) or 'generic' (a LabIMotion "
              "element; then give generic_name).")

TOOLS = [
    Tool(
        name="list_elements",
        description=(
            "List the records of one type in one collection as compact entries, with the total count for paging. "
            "`result` is `{total, page, pages, items: [{id, short_label, name, element_type, updated_at}]}`; "
            "page through it with `page`. The date filters use the update time. Vessels are not paged. "
            "Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of the collection (own, shared with you, or the id of 'All')."),
                "type": {"enum": BUILTIN + ["vessel", "generic"], "description": _TYPE_DESC},
                "generic_name": generic_name_prop(),
                "page": {"type": "integer", "minimum": 1, "default": 1, "description": "Page number, from 1."},
                "per_page": {"type": "integer", "minimum": 1, "maximum": 100, "default": 25,
                             "description": "Records per page (cell lines: the server allows at most 50)."},
                "updated_from": {"type": "string", "maxLength": 40,
                                 "description": "Only records updated after this ISO date-time."},
                "updated_to": {"type": "string", "maxLength": 40,
                               "description": "Only records updated before this ISO date-time."},
                "product_only": {"type": "boolean", "default": False,
                                 "description": "Samples only: only those that are a product of a reaction."},
            },
            "required": ["collection_id", "type"],
            "additionalProperties": False,
            "allOf": [needs_generic_name()],
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find", "elements.list_elements"),
        render=render_list_elements,
    ),
    Tool(
        name="get_elements",
        description=(
            "Read up to 25 records in one call, by type and ids. `result` is a list of `{type, id, name, "
            "short_label, data}` in the order of `ids`; `data` is the record's raw server JSON (large), or with "
            "`fields` a dict of just those entries of the record's properties (a vessel: its own fields). "
            "Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "type": {"enum": BUILTIN + ["vessel", "generic"], "description": _TYPE_DESC},
                "generic_name": generic_name_prop(),
                "ids": {"type": "array", "minItems": 1, "maxItems": 25, "uniqueItems": True,
                        "items": {"type": ["integer", "string"], "minimum": 1, "minLength": 1, "maxLength": 64},
                        "description": "Database ids (integers); for vessels UUID strings."},
                "fields": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "string", "maxLength": 100},
                           "description": "Return only these property names instead of the whole record."},
            },
            "required": ["type", "ids"],
            "additionalProperties": False,
            "allOf": [needs_generic_name(),
                      {"if": {"properties": {"type": {"const": "vessel"}}},
                       "then": {"properties": {"ids": {"items": {"type": "string"}}}},
                       "else": {"properties": {"ids": {"items": {"type": "integer"}}}}}],
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("elements.get_many", "elements.read"),
        render=render_get_elements,
    ),
    Tool(
        name="create_elements",
        description=(
            "Create one record per call: a wellplate, screen, research plan, device description, cell line sample, "
            "macromolecule sample, vessel or generic element. `fields` are set on the new record's properties "
            "(nested dicts merge into the layers of a generic element) and checked on saving. `result` is "
            "`{type, id, name, short_label}` of the new record. Writes one record in your own collection "
            "(a vessel is created at once, the others are saved after the fields are set; a failure on saving "
            "leaves nothing created). Samples and reactions are created with their own tools."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of one of your own collections that receives the record."),
                "type": {"enum": ["wellplate", "screen", "research_plan", "device_description", "cell_line",
                                  "sequence_based_macromolecule_sample", "vessel", "generic"],
                         "description": "What to create."},
                "fields": {"type": "object", "default": {},
                           "description": "Properties to set, name -> value (e.g. {'name': 'Plate 1'}); for a "
                                          "vessel its name, description, short_label, weight_amount, weight_unit."},
                "material_name": {"type": "string", "minLength": 1, "maxLength": 255,
                                  "description": "cell_line: name of the cell line material (required)."},
                "source": {"type": "string", "minLength": 1, "maxLength": 255,
                           "description": "cell_line: source of the material (required)."},
                "uniprot": {"type": "string", "minLength": 1, "maxLength": 50,
                            "description": "sequence_based_macromolecule_sample: UniProt accession (required)."},
                "template_id": {"type": "string", "minLength": 1, "maxLength": 64,
                                "description": "vessel: UUID of the vessel template (required)."},
                "klass": {"type": "string", "pattern": r"^\w{1,60}$",
                          "description": "generic: klass name of the template, e.g. 'wrk' (required)."},
            },
            "required": ["collection_id", "type"],
            "additionalProperties": False,
            "allOf": [
                {"if": {"properties": {"type": {"const": "cell_line"}}},
                 "then": {"required": ["material_name", "source"]}},
                {"if": {"properties": {"type": {"const": "sequence_based_macromolecule_sample"}}},
                 "then": {"required": ["uniprot"]}},
                {"if": {"properties": {"type": {"const": "vessel"}}}, "then": {"required": ["template_id"]}},
                {"if": {"properties": {"type": {"const": "generic"}}}, "then": {"required": ["klass"]}},
            ],
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find_own", "Collection.new_wellplate", "Collection.new_screen",
               "Collection.new_research_plan", "Collection.new_device_description", "Collection.new_cell_line",
               "Collection.new_sbmm_sample", "Collection.new_generic", "elements.create_vessel",
               "elements.set_fields", "AbstractElement.save", "elements.written"),
        render=render_create_elements,
    ),
    Tool(
        name="update_records",
        description=(
            "Change plain fields of existing records of any of the ten element types. `updates` lists up to 25 "
            "records of one type; each `fields` dict is set on the record's properties (nested dicts merge into "
            "layers) and the record is saved. `result` is `{type, saved: [ids]}`. Writes the records one after "
            "the other: a failure part-way leaves the records already saved changed and raises. Fields the ELN "
            "protects (a sample's short label) are refused."),
        input_schema={
            "type": "object",
            "properties": {
                "type": {"enum": BUILTIN + ["vessel", "generic"], "description": _TYPE_DESC},
                "generic_name": generic_name_prop(),
                "updates": {
                    "type": "array", "minItems": 1, "maxItems": 25,
                    "description": "The changes, one per record.",
                    "items": {
                        "type": "object", "additionalProperties": False, "required": ["id", "fields"],
                        "properties": {
                            "id": {"type": ["integer", "string"], "minimum": 1, "minLength": 1, "maxLength": 64,
                                   "description": "Database id (vessels: UUID string)."},
                            "fields": {"type": "object", "minProperties": 1,
                                       "description": "Properties to set, name -> value."},
                        },
                    },
                },
            },
            "required": ["type", "updates"],
            "additionalProperties": False,
            "allOf": [needs_generic_name(),
                      {"if": {"properties": {"type": {"const": "vessel"}}},
                       "then": {"properties": {"updates": {"items": {"properties": {"id": {"type": "string"}}}}}},
                       "else": {"properties": {"updates": {"items": {"properties": {"id": {"type": "integer"}}}}}}}],
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("elements.get", "elements.set_fields", "AbstractElement.save", "Vessel.save"),
        render=render_update_records,
    ),
    Tool(
        name="split_elements",
        description=(
            "Split records of one type as the ELN's \"Split\" does: each record gets a new child record, a copy of "
            "it with the next split label. Works for samples, wellplates, device descriptions, macromolecule "
            "samples, cell lines and generic elements. `result` is the list of the new records `{type, id, name, "
            "short_label}` in the order of `ids`. Creates new records in your own collection; the server does not "
            "return the new ids, so the client finds them among the newest records (a split run at the same "
            "moment by someone else can be mistaken for yours)."),
        input_schema={
            "type": "object",
            "properties": {
                "collection_id": int_id("Id of your own collection that holds the records and receives the splits."),
                "type": {"enum": list(_SPLITTERS),
                         "description": "Element type to split ('generic' needs generic_name)."},
                "generic_name": generic_name_prop(),
                "ids": {"type": "array", "minItems": 1, "maxItems": 25, "uniqueItems": True,
                        "items": {"type": "integer", "minimum": 1}, "description": "Ids of the records to split."},
            },
            "required": ["collection_id", "type", "ids"],
            "additionalProperties": False,
            "allOf": [needs_generic_name()],
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("Instance.get_root_collection", "collections.find_own", "elements.get_many", "Collection.split_samples", "Collection.split_wellplates",
               "Collection.split_device_descriptions", "Collection.split_sbmm_samples",
               "Collection.split_cell_lines", "Collection.split_generic_elements", "elements.summaries"),
        render=render_split_elements,
    ),
]
