"""Optional-service tools (M8.2, extended): SciFinder-n, reaction prediction, NMR simulation, compute tasks, sample
tasks, instruments and spectra processing. Each needs its service to be configured on the ELN."""
from typing import Any

from chemotion_api.compute import RESULT_FIELDS
from chemotion_api.mcp.catalog import Effect, Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import int_id
from chemotion_api.mcp.tools.ext_admin import _CONFIRM, _fields, _schema, _text, _when
from chemotion_api.sample_tasks import STATUSES
from chemotion_api.scifinder import STRUCTURE_TYPES
from chemotion_api.spectra import SPECTRUM_PARAMS

WORK_PACKAGE = "M8.2"
_IMPORT = ("chemotion_api.mcp.data", "ext_services")


def _start(tool: str, effects: dict[str, str], args: dict[str, Any], effect_text: str = "") -> Snippet:
    effect = effects[args["action"]]
    return Snippet(tool, effect, effect_text or None) if effect == "destructive" else Snippet(tool, effect)


def _done(action: str, **extra: Any) -> str:
    return "{'action': " + lit(action) + "".join(f", {k!r}: {lit(v)}" for k, v in extra.items()) + "}"


def _tool(name: str, description: str, schema: dict[str, Any], effect: Effect, calls: tuple[str, ...],
          render: Any) -> Tool:
    return Tool(name=name, description=description, input_schema=schema, effect=effect, work_package=WORK_PACKAGE,
                calls=calls, render=render, extended=True)


# --- scifinder_search ------------------------------------------------------------------------------------------

_SCIFINDER_EFFECTS = {"credential": "read", "search": "read"}


def render_scifinder_search(args: dict[str, Any]) -> Snippet:
    """Template of ``scifinder_search``."""
    s = _start("scifinder_search", _SCIFINDER_EFFECTS, args).add_import(*_IMPORT)
    if args["action"] == "credential":
        return s.assign("result", "ext_services.credential_row(instance.scifinder_credential())")
    return s.assign("result", f"ext_services.plain(instance.scifinder_search({lit(args['structure'])}, "
                              f"{lit(args.get('search_for', 'substances'))}, "
                              f"{lit(args.get('structure_type', 'molfile'))}))")


SCIFINDER_SCHEMA = _schema({
    "structure": _text("search: the structure as a molfile, rxnfile or CDXML text.", 1, 500000),
    "search_for": {"type": "string", "pattern": r"^\w{1,40}$", "default": "substances",
                   "description": "search: what to look for, as SciFinder-n's search menu names it, e.g. "
                                  "substances, reactions or suppliers."},
    "structure_type": {"enum": list(STRUCTURE_TYPES), "default": "molfile",
                       "description": "search: the format of `structure`."},
}, list(_SCIFINDER_EFFECTS), {"credential": ([], []), "search": (["structure"], ["search_for", "structure_type"])})


# --- predict_reaction ------------------------------------------------------------------------------------------

def render_predict_reaction(args: dict[str, Any]) -> Snippet:
    """Template of ``predict_reaction``."""
    method = "predict_products" if args["direction"] == "products" else "predict_reactants"
    return (Snippet("predict_reaction", "read").add_import(*_IMPORT)
            .assign("result", f"ext_services.plain(instance.{method}({lit(args['smiles'])}))"))


PREDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "direction": {"enum": ["products", "reactants"],
                      "description": "products predicts the likely products of the given reactants; reactants "
                                     "predicts likely reactants (retrosynthesis) of the given products."},
        "smiles": {"type": "array", "minItems": 1, "maxItems": 20,
                   "items": {"type": "string", "minLength": 1, "maxLength": 2000},
                   "description": "The SMILES of the reactants (direction products) or products (direction "
                                  "reactants)."},
    },
    "required": ["direction", "smiles"], "additionalProperties": False,
}


# --- simulate_nmr ----------------------------------------------------------------------------------------------

def render_simulate_nmr(args: dict[str, Any]) -> Snippet:
    """Template of ``simulate_nmr``."""
    return (Snippet("simulate_nmr", "read").add_import(*_IMPORT)
            .assign("result", f"ext_services.plain(instance.simulate_nmr({lit(args['molecule_id'])}))"))


SIMULATE_SCHEMA = {
    "type": "object",
    "properties": {"molecule_id": int_id("The molecule id (`molecule.id` of a sample, not the sample's id).")},
    "required": ["molecule_id"], "additionalProperties": False,
}


# --- compute_tasks ---------------------------------------------------------------------------------------------

_COMPUTE_EFFECTS = {"list": "read", "check": "write", "submit": "write", "revoke": "destructive",
                    "delete": "destructive"}


def render_compute_tasks(args: dict[str, Any]) -> Snippet:
    """Template of ``compute_tasks``."""
    a = args["action"]
    tid = lit(args.get("task_id"))
    s = _start("compute_tasks", _COMPUTE_EFFECTS, args,
               f"cancels compute task {tid} on the compute server; it cannot be started again." if a == "revoke" else
               f"deletes compute task {tid} with its results; the web UI cannot bring it back.")
    s.add_import(*_IMPORT)
    if a == "list":
        sample = f", sample_id={lit(args['sample_id'])}" if "sample_id" in args else ""
        return s.assign("result", f"ext_services.compute_tasks(instance{sample})")
    if a == "submit":
        return s.assign("result", f"ext_services.submit_compute_task(instance, {lit(args['sample_id'])})")
    s.assign("task", f"ext_services.find_compute_task(instance, {tid})")
    if a == "check":
        s.add("task.check()")
        return s.assign("result", "ext_services.compute_task_row(task)")
    if a == "revoke":
        s.add("task.revoke()")
        return s.assign("result", "ext_services.compute_task_row(task)")
    s.add("task.delete()")
    return s.assign("result", _done("delete", task_id=args["task_id"]))


COMPUTE_SCHEMA = _schema({
    "sample_id": int_id("list: only this sample's tasks. submit: the sample whose molecule is computed."),
    "task_id": int_id("check, revoke, delete: the task id."),
    "confirm": _CONFIRM,
}, list(_COMPUTE_EFFECTS), {
    "list": ([], ["sample_id"]), "check": (["task_id"], []), "submit": (["sample_id"], []),
    "revoke": (["task_id", "confirm"], []), "delete": (["task_id", "confirm"], []),
})


# --- sample_tasks ----------------------------------------------------------------------------------------------

_SAMPLE_TASK_EFFECTS = {"list": "read", "create": "write", "update": "write", "add_scan": "write",
                        "delete": "destructive"}


def render_sample_tasks(args: dict[str, Any]) -> Snippet:
    """Template of ``sample_tasks``."""
    a = args["action"]
    tid = lit(args.get("task_id"))
    s = _start("sample_tasks", _SAMPLE_TASK_EFFECTS, args,
               f"deletes the open weighing task {tid}; the web UI cannot bring it back.").add_import(*_IMPORT)
    if a == "list":
        return s.assign("result", f"ext_services.sample_tasks(instance, {lit(args.get('status', 'open'))})")
    if a == "create":
        opts = f", description={lit(args['description'])}" if "description" in args else ""
        opts += f", required_scan_results={lit(args.get('required_scan_results', 1))}"
        sample = lit(args.get("sample_id"))
        s.assign("task", f"instance.create_sample_task({sample}{opts})")
        return s.assign("result", "ext_services.sample_task_row(task)")
    s.assign("task", f"ext_services.find_sample_task(instance, {tid})")
    if a == "update":
        opts = ", ".join(f"{py}={lit(args[k])}" for k, py in (("description", "description"),
                                                              ("sample_id", "sample")) if k in args)
        s.add(f"task.update({opts})")
        return s.assign("result", "ext_services.sample_task_row(task)")
    if a == "add_scan":
        title = f", title={lit(args['title'])}" if "title" in args else ""
        s.assign("scan", f"task.add_scan_result({lit(args['file_path'])}, {lit(args['value'])}, "
                         f"{lit(args['unit'])}{title})")
        return s.assign("result", f"{{'action': 'add_scan', 'task_id': {tid}, 'scan_result': "
                                  "ext_services.plain(scan)}")
    s.add("task.delete()")
    return s.assign("result", _done("delete", task_id=args["task_id"]))


SAMPLE_TASKS_SCHEMA = _schema({
    "status": {"enum": list(STATUSES), "default": "open", "description": "list: which tasks."},
    "task_id": int_id("update, add_scan, delete: the task id."),
    "sample_id": int_id("create, update: the sample the task is for."),
    "description": _text("create, update: what to weigh.", 1, 2000),
    "required_scan_results": {"type": "integer", "minimum": 1, "maximum": 100, "default": 1,
                              "description": "create: how many scans finish the task."},
    "file_path": _text("add_scan: the image of the reading, a path in the caller's environment.", 1, 1000),
    "value": {"type": "number", "description": "add_scan: the weighed value."},
    "unit": {"type": "string", "pattern": r"^\w{1,10}$", "description": "add_scan: the unit, e.g. g."},
    "title": _text("add_scan: a title of the scan.", 1, 200),
    "confirm": _CONFIRM,
}, list(_SAMPLE_TASK_EFFECTS), {
    "list": ([], ["status"]), "create": ([], ["sample_id", "description", "required_scan_results"]),
    "update": (["task_id"], ["sample_id", "description"]),
    "add_scan": (["task_id", "file_path", "value", "unit"], ["title"]),
    "delete": (["task_id", "confirm"], []),
})
SAMPLE_TASKS_SCHEMA["allOf"].append(_when("action", "update", {"anyOf": [{"required": ["sample_id"]},
                                                                         {"required": ["description"]}]}))


# --- list_instruments ------------------------------------------------------------------------------------------

def render_list_instruments(args: dict[str, Any]) -> Snippet:
    """Template of ``list_instruments``."""
    return (Snippet("list_instruments", "read")
            .assign("result", f"instance.instruments({lit(args.get('kind', 'all'))})"))


INSTRUMENTS_SCHEMA = {
    "type": "object",
    "properties": {"kind": {"enum": ["all", "samples", "reactions", "wellplates", "screens"], "default": "all",
                            "description": "Whose analyses to take the instrument names from."}},
    "additionalProperties": False,
}


# --- spectra_process -------------------------------------------------------------------------------------------

_SPECTRA_EFFECTS = {"nmrium_url": "read", "lcms_page": "read", "convert": "read", "save": "write", "infer": "write",
                    "regenerate_edited": "write", "combine": "write", "regenerate": "destructive"}


def render_spectra_process(args: dict[str, Any]) -> Snippet:
    """Template of ``spectra_process``."""
    a = args["action"]
    s = _start("spectra_process", _SPECTRA_EFFECTS, args,
               f"deletes the generated spectra {args.get('generated_ids', [])} and queues the originals "
               f"{args.get('original_ids')} for conversion again; the deleted files cannot be restored through "
               "the web UI.").add_import(*_IMPORT)
    s.assign("spectra", "instance.spectra()")
    params = f", **{lit(args['params'])}" if "params" in args else ""
    aid = lit(args.get("attachment_id"))
    if a == "nmrium_url":
        s.assign("result", "{'nmrium_url': spectra.nmrium_url()}")
    elif a == "save":
        s.assign("spectrum", f"spectra.save({aid}{params})")
        s.assign("result", "ext_services.spectrum_row(spectrum)")
    elif a == "infer":
        s.assign("result", f"ext_services.infer_row(spectra.infer({aid}{params}))")
    elif a == "regenerate":
        s.add(f"spectra.regenerate({lit(args['original_ids'])}, {lit(args.get('generated_ids', []))})")
        s.assign("result", _done("regenerate", original_ids=args["original_ids"],
                                 generated_ids=args.get("generated_ids", [])))
    elif a == "regenerate_edited":
        molfile = f", {lit(args['molfile'])}" if "molfile" in args else ""
        s.add(f"spectra.regenerate_edited({lit(args['edited_ids'])}{molfile})")
        s.assign("result", _done("regenerate_edited", edited_ids=args["edited_ids"]))
    elif a == "lcms_page":
        polarity = f", {lit(args['polarity'])}" if "polarity" in args else ""
        s.assign("result", f"ext_services.lcms_row(spectra.lcms_page({aid}, {lit(args['retention_time'])}"
                           f"{polarity}))")
    elif a == "convert":
        molfile = f", molfile={lit(args['molfile'])}" if "molfile" in args else ""
        s.assign("result", f"ext_services.convert_to_files(instance, {lit(args['file_path'])}, "
                           f"{lit(args['output_dir'])}, {lit(args.get('mass', 0))}{molfile})")
    else:
        extras = f", extras={lit(args['extras'])}" if "extras" in args else ""
        s.add(f"spectra.combine({lit(args['attachment_ids'])}, front_index={lit(args.get('front_index', 0))}{extras})")
        s.assign("result", _done("combine", attachment_ids=args["attachment_ids"]))
    return s


def _ids(description: str, high: int = 100) -> dict[str, Any]:
    return {"type": "array", "minItems": 1, "maxItems": high, "uniqueItems": True, "items": int_id("An attachment id."),
            "description": description}


SPECTRA_SCHEMA = _schema({
    "attachment_id": int_id("save, infer, lcms_page: the attachment (a JCAMP-DX file, for lcms_page the run's "
                            "UV/Vis one)."),
    "params": _fields({k: {"type": ["string", "number", "boolean"], "maxLength": 100000} for k in SPECTRUM_PARAMS},
                      "save, infer: the peak-editor parameters, as the spectra editor sends them (strings)."),
    "original_ids": _ids("regenerate: the original spectra to convert again."),
    "generated_ids": {**_ids("regenerate: earlier results to delete."), "minItems": 0},
    "edited_ids": _ids("regenerate_edited: the edited JCAMP-DX spectra to render again."),
    "molfile": _text("regenerate_edited, convert: a structure (molfile) to render against.", 1, 200000),
    "retention_time": {"type": "number", "minimum": 0, "description": "lcms_page: the retention time wanted."},
    "polarity": {"enum": ["positive", "negative"], "description": "lcms_page: only spectra of this polarity."},
    "file_path": _text("convert: the measurement file, a path in the caller's environment.", 1, 1000),
    "output_dir": _text("convert: the folder in the caller's environment that gets `<name>.jdx` and "
                        "`<name>.png`.", 1, 1000),
    "mass": {"type": "number", "minimum": 0, "default": 0, "description": "convert: the molecular mass, for mass "
                                                                         "spectra."},
    "attachment_ids": _ids("combine: the JCAMP-DX spectra in drawing order; the last one must belong to an "
                           "analysis.", 20),
    "front_index": {"type": "integer", "minimum": 0, "maximum": 19, "default": 0,
                    "description": "combine: which of `attachment_ids` (by position) is drawn in front."},
    "extras": _text("combine: extra drawing options, as the spectra editor sends them.", 1, 10000),
    "confirm": _CONFIRM,
}, list(_SPECTRA_EFFECTS), {
    "nmrium_url": ([], []), "save": (["attachment_id"], ["params"]), "infer": (["attachment_id"], ["params"]),
    "regenerate": (["original_ids", "confirm"], ["generated_ids"]),
    "regenerate_edited": (["edited_ids"], ["molfile"]),
    "lcms_page": (["attachment_id", "retention_time"], ["polarity"]),
    "convert": (["file_path", "output_dir"], ["mass", "molfile"]),
    "combine": (["attachment_ids"], ["front_index", "extras"]),
})


TOOLS = [
    _tool(
        "scifinder_search",
        "Search SciFinder-n with your stored credential. `action` credential (`result` is `{present, id, "
        "expires_at, updated_at}`; the tokens are never returned; `present` false means you have to sign in to "
        "SciFinder-n in the ELN's web UI first) and search (`structure` as molfile, rxnfile or CDXML, "
        "`search_for` such as substances, reactions or suppliers, `structure_type`; `result` is SciFinder-n's "
        "answer as the ELN passes it on). The ELN sends the structure to SciFinder-n; nothing is stored in the "
        "ELN. Changes nothing in the ELN. Needs SciFinder-n to be configured on the ELN and, for the search, a "
        "valid stored credential.",
        SCIFINDER_SCHEMA, "read",
        ("Instance.scifinder_credential", "Instance.scifinder_search", "ext_services.credential_row",
         "ext_services.plain"),
        render_scifinder_search),
    _tool(
        "predict_reaction",
        "Predict a reaction with the ELN's inference server: direction `products` gives the likely products of "
        "reactants, `reactants` the likely reactants of products (retrosynthesis), from `smiles`. `result` is "
        "the server's prediction. Changes nothing. Needs the reaction prediction service (inference server) to "
        "be configured on the ELN and the `reactionPrediction` feature switched on for you.",
        PREDICT_SCHEMA, "read",
        ("Instance.predict_products", "Instance.predict_reactants", "ext_services.plain"), render_predict_reaction),
    _tool(
        "simulate_nmr",
        "Simulate the 1H and 13C NMR spectra of a molecule (`molecule_id`) with nmrdb.org through the ELN. "
        "`result` is `{response_1h, response_13c}` as the server caches them. The ELN sends the structure to "
        "nmrdb.org. Changes nothing you can see. Needs the NMR simulation (nmrdb.org) to be reachable from the "
        "ELN.",
        SIMULATE_SCHEMA, "read", ("Instance.simulate_nmr", "ext_services.plain"), render_simulate_nmr),
    _tool(
        "compute_tasks",
        "Manage your quantum-chemistry compute tasks. `action` list (optional `sample_id`; `result` is `[{id, "
        "sample_id, status, results}]`, newest first, `results` holding the computed properties "
        + ", ".join(RESULT_FIELDS) + " once there), check (`task_id`: asks the compute server for the status and "
        "updates it; the task's row), submit (`sample_id`: sends the sample's molecule to the compute server; "
        "`result` is `{action, sample_id, task}`, `task` null while the server has not listed it), revoke "
        "(`task_id`, `confirm: true`: cancels it; the task's row) and delete (`task_id`, `confirm: true`: "
        "deletes the task with its results). Revoke and delete are destructive; check and submit write. Needs "
        "the compute server to be configured on the ELN (`compute_config`) and allowed for you.",
        COMPUTE_SCHEMA, "destructive",
        ("Instance.compute_tasks", "Instance.submit_compute_task", "Instance.get_sample", "ComputeTask.check",
         "ComputeTask.revoke", "ComputeTask.delete", "ext_services.compute_tasks", "ext_services.compute_task_row",
         "ext_services.find_compute_task", "ext_services.submit_compute_task"),
        render_compute_tasks),
    _tool(
        "sample_tasks",
        "Manage weighing tasks that a lab device or app fulfils with scans of the balance. `action` list "
        "(`status` open, with_missing_scan_results or done; `result` is `[{id, description, sample_id, "
        "required_scan_results, done, result_value, result_unit, scan_results}]`), create (optional `sample_id`, "
        "`description`, `required_scan_results`; the task's row), update (`task_id` and `sample_id` and/or "
        "`description`; a task with all its scans and a sample is finished by the server at once), add_scan "
        "(`task_id`, `file_path` of the image, `value`, `unit`, optional `title`; `result` is `{action, "
        "task_id, scan_result}`) and delete (`task_id`, `confirm: true`: only an open task can be deleted). "
        "Delete is destructive, the other writing actions write. Needs weighing tasks to be enabled on the ELN "
        "(the `weighing_tasks` UI component).",
        SAMPLE_TASKS_SCHEMA, "destructive",
        ("Instance.sample_tasks", "Instance.create_sample_task", "SampleTask.update", "SampleTask.add_scan_result",
         "SampleTask.delete", "ext_services.sample_tasks", "ext_services.sample_task_row",
         "ext_services.find_sample_task", "ext_services.plain"),
        render_sample_tasks),
    _tool(
        "list_instruments",
        "List the instrument names used in your analyses, as the analysis editor suggests them, for all records or "
        "one record type (`kind`). `result` is a list of names. Changes nothing. Needs the instruments list "
        "feature to be available on the ELN; the list is empty until analyses name instruments.",
        INSTRUMENTS_SCHEMA, "read", ("Instance.instruments",), render_list_instruments),
    _tool(
        "spectra_process",
        "Process spectra with the ELN's ChemSpectra service. `action` save (`attachment_id`, `params`: writes a "
        "processed spectrum as a new JCAMP-DX attachment; `result` is `{id, state, predictions, size}`), infer "
        "(`attachment_id`, `params`: predicts and checks the spectrum against the sample's structure; `result` "
        "is `{spectrum, predict}`), regenerate (`original_ids`, optional `generated_ids`, `confirm: true`: "
        "DELETES the generated attachments and converts the originals again), regenerate_edited "
        "(`edited_ids`, optional `molfile`: renders edited spectra again), combine (`attachment_ids`, "
        "`front_index`, `extras`: stores one combined image in the last spectrum's dataset), lcms_page "
        "(`attachment_id`, `retention_time`, optional `polarity`: `result` is the closest mass spectrum page of "
        "an LC-MS run with its JCAMP-DX file as bytes in `content`), convert (`file_path`, `output_dir`, "
        "optional `mass`, `molfile`: converts a file without storing it in the ELN and writes `<name>.jdx` and "
        "`<name>.png` into `output_dir`; `result` is `{jcamp, image}` with the paths; refuses to overwrite) and "
        "nmrium_url (`result` is `{nmrium_url}`). Regenerate is destructive; save, infer, regenerate_edited and "
        "combine write; the rest read. Needs the ChemSpectra service to be configured on the ELN and "
        "reachable.",
        SPECTRA_SCHEMA, "destructive",
        ("Instance.spectra", "Spectra.save", "Spectra.infer", "Spectra.regenerate", "Spectra.regenerate_edited",
         "Spectra.combine", "Spectra.lcms_page", "Spectra.convert", "Spectra.nmrium_url",
         "ext_services.spectrum_row", "ext_services.infer_row", "ext_services.lcms_row",
         "ext_services.convert_to_files"),
        render_spectra_process),
]
