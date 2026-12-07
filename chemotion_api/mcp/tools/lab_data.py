"""Lab data tools (M4.2): spectrum information and safety data of samples."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.lab_data import VENDORS
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.analyses import PATH, record_props
from chemotion_api.mcp.tools.elements import int_id, needs_generic_name

PRODUCT_NUMBER = {"type": "string", "pattern": r"^[A-Za-z0-9._-]{1,64}$",
                  "description": "The vendor's product number (letters, digits, '.', '_', '-')."}


def render_get_spectrum(args: dict[str, Any]) -> Snippet:
    """Template of ``get_spectrum``."""
    extra = f", generic_name={lit(args['generic_name'])}" if args.get("generic_name") else ""
    s = Snippet("get_spectrum", "read").add_import("chemotion_api.mcp.data", "elements", "lab_data")
    s.assign("record", f"elements.get(instance, {lit(args['type'])}, {lit(args['id'])}{extra})")
    options = []
    if args.get("dataset_id") is not None:
        options.append(f"dataset_id={lit(args['dataset_id'])}")
    if args.get("include_files"):
        options.append("include_files=True")
    tail = (", " + ", ".join(options)) if options else ""
    return s.assign("result", f"lab_data.spectrum(record, {lit(args['analysis_id'])}{tail})")


def render_get_safety_data(args: dict[str, Any]) -> Snippet:
    """Template of ``get_safety_data``."""
    s = Snippet("get_safety_data", "read").add_import("chemotion_api.mcp.data", "lab_data")
    extra = ", extract=True" if args.get("extract") else ""
    return s.assign("result", f"lab_data.safety_data(instance, {lit(args['sample_ids'])}{extra})")


def render_save_safety_sheet(args: dict[str, Any]) -> Snippet:
    """Template of ``save_safety_sheet``."""
    name, key = VENDORS[args["vendor"]]
    s = Snippet("save_safety_sheet", "write").add_import("chemotion_api.mcp.data", "lab_data")
    s.assign("sample", f"instance.get_sample({lit(args['sample_id'])})")
    if args["source"] == "vendor":
        info = {"vendor": name, "sdsLink": args["sds_link"], "productNumber": args["product_number"]}
        s.assign("chemical", "sample.get_chemical()")
        s.add(f"lab_data.set_vendor_info(chemical, {lit(args['cas'])}, {lit(key)}, {lit(info)})")
        s.assign("chemical", f"sample.save_vendor_safety_sheet(chemical, {lit(key)})")
    else:
        info = {"productNumber": args["product_number"]}
        if args.get("product_link"):
            info["productLink"] = args["product_link"]
        cas = f", cas={lit(args['cas'])}" if args.get("cas") else ""
        s.assign("chemical", f"sample.attach_safety_sheet({lit(args['path'])}, {lit(name)}, {lit(key)}, "
                             f"{lit(info)}{cas})")
    return s.assign("result", "lab_data.written(sample, chemical)")


TOOLS = [
    Tool(
        name="get_spectrum",
        description=(
            "Get what the ELN knows about the spectrum of an analysis or dataset, to interpret it against the "
            "structure. It reads what the ELN already stores and calls no ChemSpectra processing. `result` is "
            "`{type, id, short_label, structure, analysis_id, name, kind, status, content, datasets}`: `structure` "
            "is the sample's molecule (`smiles`, `inchikey`, `formula`, `molecular_weight`, `names`), a reaction's "
            "`materials`, else null; `content` the analysis text (the peak list or summary of the spectra editor); "
            "each dataset has `attachments` `{id, filename, aasm_state, content_type, filesize, thumb, is_jcamp, "
            "is_peak, is_edited}`. With `include_files` the JCAMP files also carry their bytes under `content` "
            "(the one place `result` holds bytes). Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                **record_props(),
                "analysis_id": int_id("Database id of the analysis (see get_analyses)."),
                "dataset_id": int_id("Only this dataset of the analysis."),
                "include_files": {"type": "boolean", "default": False,
                                  "description": "Also download the JCAMP files (.jdx/.dx) and return their bytes."},
            },
            "required": ["type", "id", "analysis_id"],
            "additionalProperties": False,
            "allOf": [needs_generic_name()],
        },
        effect="read", work_package="M4.2",
        calls=("elements.get", "lab_data.spectrum"), render=render_get_spectrum,
    ),
    Tool(
        name="get_safety_data",
        description=(
            "Get the safety data the ELN itself stores for samples, from the Chemicals tab (GHS pictograms, H and "
            "P statements, SDS files, physical properties). The ELN stores no signal word, so none is returned. "
            "`result` is a list in the order of `sample_ids` of `{sample_id, short_label, name, cas, "
            "has_chemical_record, vendor, safety_phrases: {pictograms, h_statements, p_statements}, safety_sheets "
            "(stored SDS paths), physical: {melting_point, boiling_point, flash_point, density, refractive_index, "
            "solubility, form, color}}`; with `extract` each also has `extracted`, the H/P statements and section "
            "9 data the server reads out of each stored SDS (needs the server's PDF service; a scanned PDF fails "
            "with an `error` for that file). A sample whose Chemicals tab you may not read has `error`. Changes "
            "nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "sample_ids": {"type": "array", "minItems": 1, "maxItems": 25, "uniqueItems": True,
                               "items": {"type": "integer", "minimum": 1}, "description": "Ids of the samples."},
                "extract": {"type": "boolean", "default": False,
                            "description": "Also read statements out of the stored safety data sheets."},
            },
            "required": ["sample_ids"],
            "additionalProperties": False,
        },
        effect="read", work_package="M4.2",
        calls=("lab_data.safety_data",), render=render_get_safety_data,
    ),
    Tool(
        name="save_safety_sheet",
        description=(
            "Save a safety data sheet on a sample, from a found vendor product or an uploaded PDF. "
            "`source: 'vendor'` has the ELN's server download the sheet from `sds_link` (a link the vendor lookup "
            "of the Chemicals tab gave; the ELN accepts its allowed vendor hosts only) and needs `cas`, "
            "`product_number` and `sds_link`; `source: 'pdf'` uploads the file at `path` (a path in the caller's "
            "Python environment) and needs `path` and `product_number`. A sample holds a limited number of sheets, "
            "and the same sheet twice is refused. `result` is `{sample_id, cas, safety_sheets}` with the stored "
            "paths. Writes the sample's Chemicals record (creating it if needed) and a file."),
        input_schema={
            "type": "object",
            "properties": {
                "sample_id": int_id("Id of the sample."),
                "source": {"enum": ["vendor", "pdf"], "description": "Download from the vendor, or upload a PDF."},
                "vendor": {"enum": list(VENDORS), "description": "The sheet's vendor."},
                "product_number": PRODUCT_NUMBER,
                "cas": {"type": "string", "pattern": r"^\d{2,7}-\d{2}-\d$",
                        "description": "CAS number of the substance (required for 'vendor')."},
                "sds_link": {"type": "string", "maxLength": 2000, "pattern": r"^https://",
                             "description": "vendor: link of the sheet (https)."},
                "product_link": {"type": "string", "maxLength": 2000, "pattern": r"^https://",
                                 "description": "pdf: optional link of the vendor's product page."},
                "path": {**PATH, "description": "pdf: path of the PDF, in the Python environment that runs the snippet."},
            },
            "required": ["sample_id", "source", "vendor", "product_number"],
            "additionalProperties": False,
            "allOf": [
                {"if": {"properties": {"source": {"const": "vendor"}}},
                 "then": {"required": ["cas", "sds_link"], "properties": {"path": False, "product_link": False}}},
                {"if": {"properties": {"source": {"const": "pdf"}}},
                 "then": {"required": ["path"], "properties": {"sds_link": False}}},
            ],
        },
        effect="write", work_package="M4.2",
        calls=("Instance.get_sample", "Sample.get_chemical", "lab_data.set_vendor_info",
               "Sample.save_vendor_safety_sheet", "Sample.attach_safety_sheet", "lab_data.written"),
        render=render_save_safety_sheet,
    ),
]
