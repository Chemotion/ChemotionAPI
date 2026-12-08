"""Administration tools (M8.1, extended): users, groups, devices, system, support links, ontologies and the
predefined text templates. All need an administrator login (the text templates also the global editor right)."""
from typing import Any

from chemotion_api.mcp.catalog import Effect, Tool
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import int_id

WORK_PACKAGE = "M8.1"
_IMPORT = ("chemotion_api.mcp.data", "ext_admin")
_NEEDS_ADMIN = "Needs an administrator login (it fails with a permission error otherwise)."


def _when(prop: str, value: Any, then: dict[str, Any]) -> dict[str, Any]:
    return {"if": {"properties": {prop: {"const": value}}, "required": [prop]}, "then": then}


def _branches(spec: dict[str, tuple[list[str], list[str]]]) -> list[dict[str, Any]]:
    """``if``/``then`` per action: ``{action: (required, optional)}``; no other property is allowed."""
    return [_when("action", action, {"required": list(req), "propertyNames": {"enum": ["action", *req, *opt]}})
            for action, (req, opt) in spec.items()]


def _schema(props: dict[str, Any], actions: list[str], spec: dict[str, tuple[list[str], list[str]]]
            ) -> dict[str, Any]:
    assert set(spec) == set(actions), (set(spec) ^ set(actions))
    return {"type": "object",
            "properties": {"action": {"enum": actions, "description": "What to do (see the tool description)."},
                           **props},
            "required": ["action"], "additionalProperties": False, "allOf": _branches(spec)}


_CONFIRM = {"const": True, "description": "Must be true: the action cannot be undone through the web UI."}
_ABBR = {"type": "string", "minLength": 1, "maxLength": 20, "description": "The name abbreviation (initials)."}


def _start(tool: str, effects: dict[str, str], args: dict[str, Any], effect_text: str = "") -> Snippet:
    effect = effects[args["action"]]
    s = Snippet(tool, effect, effect_text or None) if effect == "destructive" else Snippet(tool, effect)
    return s.add_import(*_IMPORT).assign("admin", "ext_admin.admin_user(instance)")


def _done(action: str, **extra: Any) -> str:
    return "{'action': " + lit(action) + "".join(f", {k!r}: {lit(v)}" for k, v in extra.items()) + "}"


# --- admin_users -----------------------------------------------------------------------------------------------

_USER_EFFECTS = {"find": "read", "default_space": "read", "create": "write", "update": "write", "lock": "write",
                 "unlock": "write", "restore": "write", "set_default_space": "write", "delete": "destructive"}
_USER_FIELDS = {
    "email": {"type": "string", "minLength": 3, "maxLength": 255},
    "first_name": {"type": "string", "minLength": 1, "maxLength": 100},
    "last_name": {"type": "string", "minLength": 1, "maxLength": 100},
    "name_abbreviation": _ABBR,
    "type": {"enum": ["Person", "Admin"]},
    "allocated_space": {"type": "integer", "minimum": 0, "maximum": 100000000},
    "account_active": {"type": "boolean"},
    "enable": {"type": "boolean"},
    "confirm_user": {"type": "boolean"},
    "reconfirm_user": {"type": "boolean"},
}


def render_admin_users(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_users``."""
    a = args["action"]
    uid = lit(args.get("id"))
    s = _start("admin_users", _USER_EFFECTS, args,
               f"soft-deletes the account of user {uid} ({args.get('name_abbreviation')}); the user can no longer "
               "log in and an administrator has to restore the account.")
    if a == "find":
        types = f", types={lit(args['types'])}" if "types" in args else ""
        s.assign("result", f"ext_admin.plain(admin.find_users({lit(args['name'])}{types}, "
                           f"limit={lit(args.get('limit', 5))}))")
    elif a == "create":
        s.assign("user", f"admin.create_person({lit(args['first_name'])}, {lit(args['last_name'])}, "
                         f"{lit(args['name_abbreviation'])}, {lit(args['password'])}, {lit(args['email'])})")
        s.assign("result", "ext_admin.user_row(user)")
    elif a in ("update", "lock", "unlock"):
        fields = args["fields"] if a == "update" else {"enable": a == "unlock"}
        s.assign("record", f"admin.update_user({uid}, **{lit(fields)})")
        s.assign("result", "ext_admin.user_record(record)")
    elif a == "delete":
        s.add(f"admin.delete_user({uid}, confirm={lit(args['name_abbreviation'])})")
        s.assign("result", _done("delete", id=args["id"]))
    elif a == "restore":
        extra = f", user_id={lit(args['user_id'])}" if "user_id" in args else ""
        s.assign("result", f"ext_admin.plain(admin.restore_user({lit(args['name_abbreviation'])}{extra}))")
    elif a == "default_space":
        s.assign("result", "{'default_allocated_space_mb': admin.default_allocated_space()}")
    else:
        s.add(f"admin.set_default_allocated_space({lit(args['megabytes'])})")
        s.assign("result", "{'default_allocated_space_mb': admin.default_allocated_space()}")
    return s


# --- admin_user_access -----------------------------------------------------------------------------------------

_ACCESS_EFFECTS = {"set_rights": "write", "two_factor_link": "write", "reset_password": "destructive",
                   "disable_two_factor": "destructive"}
_RIGHTS = ("templates_moderator", "molecule_editor", "converter_admin", "text_template_editor",
           "generic_elements_admin", "generic_segments_admin", "generic_datasets_admin")


def render_admin_user_access(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_user_access``."""
    a = args["action"]
    uid = lit(args["user_id"])
    s = _start("admin_user_access", _ACCESS_EFFECTS, args,
               f"replaces the password of user {uid}; the old one stops working and the web UI cannot restore it."
               if a == "reset_password" else
               f"switches off the two-factor login of user {uid}; the user has to set it up again.")
    if a == "set_rights":
        rights = ", ".join(f"{k}={lit(args[k])}" for k in _RIGHTS if k in args)
        s.assign("record", f"admin.set_user_rights({uid}, {rights})")
        s.assign("result", "{'action': 'set_rights', 'user_id': " + uid + ", 'profile': ext_admin.plain(record)}")
    elif a == "reset_password":
        s.assign("result", f"ext_admin.reset_password(admin, {uid}, {lit(args.get('password'))})")
    elif a == "disable_two_factor":
        s.add(f"admin.disable_two_factor({uid})")
        s.assign("result", _done("disable_two_factor", user_id=args["user_id"]))
    else:
        s.assign("result", f"{{'user_id': {uid}, 'link': admin.two_factor_enable_link({uid})}}")
    return s


# --- admin_groups ----------------------------------------------------------------------------------------------

_GROUP_EFFECTS = {"list": "read", "create": "write", "add_members": "write", "remove_members": "write",
                  "set_admin": "write", "remove_devices": "write", "delete": "destructive"}


def render_admin_groups(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_groups``."""
    a = args["action"]
    gid = lit(args.get("group_id"))
    s = _start("admin_groups", _GROUP_EFFECTS, args,
               f"deletes group {gid} ({args.get('name_abbreviation')}) with its memberships; the web UI cannot "
               "bring it back.")
    if a == "list":
        name = f", {lit(args['name'])}" if "name" in args else ""
        s.assign("result", f"ext_admin.groups(admin{name})")
    elif a == "create":
        s.assign("created", f"admin.create_group({lit(args['first_name'])}, {lit(args['last_name'])}, "
                            f"{lit(args['name_abbreviation'])})")
        s.assign("result", "ext_admin.group_after(admin, created.id)")
    elif a == "add_members":
        s.assign("result", f"ext_admin.add_members(instance, admin, {gid}, {lit(args['user_ids'])})")
    elif a == "remove_members":
        s.assign("result", f"ext_admin.remove_members(admin, {gid}, {lit(args['user_ids'])})")
    elif a == "set_admin":
        s.assign("result", f"ext_admin.set_group_admin(admin, {gid}, {lit(args['user_id'])}, {lit(args['admin'])})")
    elif a == "remove_devices":
        s.assign("result", f"ext_admin.detach_devices(admin, {gid}, {lit(args['device_ids'])})")
    else:
        s.assign("result", f"ext_admin.delete_group(admin, {gid}, {lit(args['name_abbreviation'])})")
    return s


# --- admin_devices ---------------------------------------------------------------------------------------------

_DEVICE_EFFECTS = {"list": "read", "get": "read", "create": "write", "update": "write", "remove_user": "write",
                   "test_sftp": "read", "local_collectors": "read", "get_metadata": "read",
                   "save_metadata": "write", "sync_metadata": "write", "delete": "destructive"}
_TEXT = {"type": "string", "maxLength": 500}
_MAYBE = {"type": ["string", "boolean", "integer", "null"], "maxLength": 500}
_DEVICE_FIELDS: dict[str, Any] = {
    "name": {"type": "string", "minLength": 1, "maxLength": 200},
    "name_abbreviation": _ABBR,
    "email": _TEXT, "serial_number": _TEXT, "verification_status": _TEXT,
    "account_active": {"type": "boolean"}, "visibility": _MAYBE,
    "people": {"type": "array", "maxItems": 500, "items": {"type": "integer", "minimum": 1}},
    "groups": {"type": "array", "maxItems": 500, "items": {"type": "integer", "minimum": 1}},
    "datacollector_fields": {"type": "boolean"}, "datacollector_method": _TEXT, "datacollector_dir": _TEXT,
    "datacollector_host": _TEXT, "datacollector_user": _TEXT, "datacollector_authentication": _TEXT,
    "datacollector_key_name": _TEXT, "datacollector_user_level_selected": {"type": "boolean"},
    "datacollector_number_of_files": _MAYBE, "novnc_target": _TEXT, "novnc_token": _TEXT, "novnc_password": _TEXT,
}
_METADATA_FIELDS: dict[str, Any] = {
    "name": _TEXT, "doi": _TEXT, "url": _TEXT, "landing_page": _TEXT, "type": _TEXT, "description": _TEXT,
    "publisher": _TEXT, "publication_year": {"type": ["integer", "string"], "maxLength": 10},
    "data_cite_state": _TEXT,
    "owners": {"type": "array", "maxItems": 50, "items": {"type": "object"}},
    "manufacturers": {"type": "array", "maxItems": 50, "items": {"type": "object"}},
    "dates": {"type": "array", "maxItems": 50, "items": {"type": "object"}},
}


def render_admin_devices(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_devices``."""
    a = args["action"]
    did = lit(args.get("device_id"))
    s = _start("admin_devices", _DEVICE_EFFECTS, args,
               f"deletes device {did} ({args.get('name_abbreviation')}) with its user access and data collector "
               "settings; the web UI cannot bring it back.")
    if a == "list":
        name = f"{lit(args['name'])}, " if "name" in args else "None, "
        s.assign("result", f"ext_admin.devices(admin, {name}{lit(args.get('limit', 5))})")
    elif a == "get":
        s.assign("result", f"ext_admin.device_row(admin.get_device({did}))")
    elif a == "create":
        extra = "".join(f", {k}={lit(args[k])}" for k in ("email", "serial_number") if k in args)
        s.assign("device", f"admin.create_device({lit(args['name'])}, {lit(args['name_abbreviation'])}{extra})")
        s.assign("result", "ext_admin.device_row(admin.get_device(device.id))")
    elif a == "update":
        s.assign("record", f"admin.update_device({did}, **{lit(args['fields'])})")
        s.assign("result", "ext_admin.device_row(record)")
    elif a == "delete":
        s.add(f"admin.delete_device({did}, confirm={lit(args['name_abbreviation'])})")
        s.assign("result", _done("delete", device_id=args["device_id"]))
    elif a == "remove_user":
        s.add(f"admin.remove_device_user({did}, {lit(args['user_id'])})")
        s.assign("result", _done("remove_user", device_id=args["device_id"], user_id=args["user_id"]))
    elif a == "test_sftp":
        extra = "".join(f", {k}={lit(args[k])}" for k in ("authentication", "key_name", "method") if k in args)
        s.assign("result", f"admin.test_sftp({did}, {lit(args['host'])}, {lit(args['user'])}{extra})")
    elif a == "local_collectors":
        s.assign("result", "ext_admin.plain(admin.local_collectors())")
    elif a == "get_metadata":
        s.assign("result", f"ext_admin.plain(admin.device_metadata({did}))")
    elif a == "save_metadata":
        s.assign("result", f"ext_admin.plain(admin.save_device_metadata({did}, **{lit(args['metadata'])}))")
    else:
        s.assign("result", f"ext_admin.plain(admin.sync_device_metadata({did}))")
    return s


# --- admin_system ----------------------------------------------------------------------------------------------

_SYSTEM_EFFECTS = {"disk_usage": "read", "jobs": "read", "matrices": "read", "spectra_layouts": "read",
                   "restart_job": "write", "queue_task": "write", "update_matrix": "write",
                   "save_data_types": "destructive"}
_TASKS = ["collection_restore", "install_ketcher2", "rerender_reactions"]
_MATRIX_FIELDS: dict[str, Any] = {
    "label": {"type": "string", "maxLength": 200}, "enabled": {"type": ["boolean", "integer"]},
    "include_ids": {"type": "array", "maxItems": 1000, "items": {"type": "integer", "minimum": 1}},
    "exclude_ids": {"type": "array", "maxItems": 1000, "items": {"type": "integer", "minimum": 1}},
    "configs": {"type": "object"},
}


def render_admin_system(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_system``."""
    a = args["action"]
    s = _start("admin_system", _SYSTEM_EFFECTS, args,
               "replaces the ELN's whole mapping of spectra layouts to data types with the one given.")
    if a == "disk_usage":
        s.assign("result", "ext_admin.plain(admin.disk_usage())")
    elif a == "jobs":
        s.assign("result", "ext_admin.jobs(admin.jobs())")
    elif a == "matrices":
        s.assign("result", "ext_admin.plain(admin.matrices())")
    elif a == "spectra_layouts":
        s.assign("result", "ext_admin.plain(instance.spectra().layouts())")
    elif a == "restart_job":
        s.add(f"admin.restart_job({lit(args['job_id'])})")
        s.assign("result", _done("restart_job", job_id=args["job_id"]))
    elif a == "queue_task":
        s.add(f"admin.queue_admin_task({lit(args['task'])})")
        s.assign("result", _done("queue_task", task=args["task"]))
    elif a == "update_matrix":
        s.add(f"admin.update_matrix({lit(args['matrix_id'])}, **{lit(args['fields'])})")
        s.assign("result", f"ext_admin.matrix(admin, {lit(args['matrix_id'])})")
    else:
        s.add(f"admin.save_spectra_data_types({lit(args['data_types'])})")
        s.assign("result", "{'action': 'save_data_types', 'layouts': " + lit(sorted(args["data_types"])) + "}")
    return s


# --- admin_support_links ---------------------------------------------------------------------------------------

_LINK_EFFECTS = {"list": "read", "add": "write", "update": "write", "delete": "destructive"}
_LINK_FIELDS: dict[str, Any] = {
    "label": {"type": "string", "minLength": 1, "maxLength": 200},
    "url": {"type": "string", "minLength": 1, "maxLength": 2000},
    "position": {"type": "integer", "minimum": 0, "maximum": 10000},
    "enabled": {"type": "boolean"},
}


def render_admin_support_links(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_support_links``."""
    a = args["action"]
    s = _start("admin_support_links", _LINK_EFFECTS, args,
               f"deletes the Info & support link {args.get('link_id')}; the web UI cannot bring it back.")
    if a == "list":
        s.assign("result", "ext_admin.plain(admin.info_support_links())")
    elif a == "add":
        extra = "".join(f", {k}={lit(args[k])}" for k in ("position", "enabled") if k in args)
        s.assign("result", f"ext_admin.plain(admin.add_info_support_link({lit(args['label'])}, "
                           f"{lit(args['url'])}{extra}))")
    elif a == "update":
        s.assign("result", f"ext_admin.plain(admin.update_info_support_link({lit(args['link_id'])}, "
                           f"**{lit(args['fields'])}))")
    else:
        s.add(f"admin.delete_info_support_link({lit(args['link_id'])})")
        s.assign("result", _done("delete", link_id=args["link_id"]))
    return s


# --- admin_ontologies ------------------------------------------------------------------------------------------

_ONTOLOGY_EFFECTS = {"import_terms": "destructive", "set_terms": "write"}


def render_admin_ontologies(args: dict[str, Any]) -> Snippet:
    """Template of ``admin_ontologies``."""
    a = args["action"]
    s = _start("admin_ontologies", _ONTOLOGY_EFFECTS, args,
               f"replaces the terms of the ontology named like {args.get('owl_file')} with those of the file; "
               "the web UI cannot bring the old terms back.")
    if a == "import_terms":
        s.add(f"admin.import_ols_terms({lit(args['owl_file'])})")
        s.assign("result", _done("import_terms", owl_file=args["owl_file"]))
    else:
        s.add(f"admin.set_ols_terms_enabled({lit(args['owl_name'])}, enable={lit(args.get('enable', []))}, "
              f"disable={lit(args.get('disable', []))})")
        s.assign("result", _done("set_terms", owl_name=args["owl_name"], enabled=args.get("enable", []),
                                 disabled=args.get("disable", [])))
    return s


# --- edit_predefined_text_templates ----------------------------------------------------------------------------

_TEMPLATE_EFFECTS = {"create": "write", "change": "write", "toolbar": "read", "set_toolbar": "write",
                     "delete": "destructive"}


def render_edit_predefined_text_templates(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_predefined_text_templates``."""
    a = args["action"]
    s = Snippet("edit_predefined_text_templates", _TEMPLATE_EFFECTS[a],
                f"deletes the predefined text template {args.get('name')!r} for everyone; the web UI cannot "
                "bring it back." if a == "delete" else None)
    s.add_import(*_IMPORT).add_import("chemotion_api.mcp.data", "account")
    s.assign("templates", "instance.text_templates()")
    data = f"account.template_data(text={lit(args.get('text'))}, ops={lit(args.get('ops'))})"
    if a == "create":
        s.assign("created", f"templates.create_predefined({lit(args['name'])}, {data})")
        s.assign("result", "account.template_row(created)")
    elif a == "change":
        s.assign("template", f"ext_admin.predefined_template(templates, {lit(args['name'])})")
        if "new_name" in args:
            s.add(f"template.name = {lit(args['new_name'])}")
        if "text" in args or "ops" in args:
            s.add(f"template.data = {data}")
        s.assign("saved", "templates.update_predefined(template)")
        s.assign("result", "account.template_row(saved)")
    elif a == "delete":
        s.add(f"templates.delete_predefined({lit(args['name'])})")
        s.assign("result", _done("delete", name=args["name"]))
    elif a == "toolbar":
        s.assign("result", f"templates.toolbar({lit(args['element_type'])})")
    else:
        s.assign("result", f"templates.set_toolbar({lit(args['element_type'])}, {lit(args['groups'])})")
    return s


_BODY = {
    "text": {"type": "string", "minLength": 1, "maxLength": 20000, "description": "The template as plain text."},
    "ops": {"type": "array", "minItems": 1, "maxItems": 500, "items": {"type": "object"},
            "description": "The template as Quill delta operations, e.g. [{'insert': 'text'}]."},
}


def _user_ids(description: str) -> dict[str, Any]:
    return {"type": "array", "minItems": 1, "maxItems": 100, "uniqueItems": True, "items": int_id("A user id."),
            "description": description}


def _fields(props: dict[str, Any], description: str) -> dict[str, Any]:
    return {"type": "object", "minProperties": 1, "properties": props, "additionalProperties": False,
            "description": description}


def _tool(name: str, description: str, schema: dict[str, Any], effect: Effect, calls: tuple[str, ...],
          render: Any, needs_admin: bool = True) -> Tool:
    base = ("ext_admin.admin_user", "Instance.get_user") if needs_admin else ()
    return Tool(name=name, description=description, input_schema=schema, effect=effect,
                work_package=WORK_PACKAGE, calls=(*base, *calls), render=render, extended=True)


def _uid(description: str) -> dict[str, Any]:
    return int_id(description)


def _text(description: str, low: int = 1, high: int = 200) -> dict[str, Any]:
    return {"type": "string", "minLength": low, "maxLength": high, "description": description}


USERS_SCHEMA = _schema({
    "name": _text("find: the name to look for.", 1, 100),
    "types": {"type": "array", "minItems": 1, "maxItems": 4, "uniqueItems": True,
              "items": {"enum": ["Person", "Group", "Device", "Admin"]},
              "description": "find: the kinds of account to search (all by default)."},
    "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 5,
              "description": "find: the most users to return."},
    "id": _uid("update, lock, unlock, delete: the user id."),
    "user_id": _uid("restore: the id of the deleted account (when the abbreviation is ambiguous)."),
    "first_name": _text("create: the first name.", 1, 100),
    "last_name": _text("create: the last name.", 1, 100),
    "name_abbreviation": _text("create: the new initials. delete: the abbreviation of the account, as a check. "
                               "restore: the deleted account's.", 1, 20),
    "email": _text("create: the e-mail address.", 3, 255),
    "password": _text("create: the password (8+ characters).", 8, 200),
    "fields": _fields(_USER_FIELDS, "update: the account fields to change."),
    "megabytes": {"type": "integer", "minimum": 0, "maximum": 100000000,
                  "description": "set_default_space: the disk space of new users in MB."},
    "confirm": _CONFIRM,
}, list(_USER_EFFECTS), {
    "find": (["name"], ["types", "limit"]),
    "create": (["first_name", "last_name", "name_abbreviation", "password", "email"], []),
    "update": (["id", "fields"], []), "lock": (["id"], []), "unlock": (["id"], []),
    "delete": (["id", "name_abbreviation", "confirm"], []),
    "restore": (["name_abbreviation"], ["user_id"]),
    "default_space": ([], []), "set_default_space": (["megabytes"], []),
})

ACCESS_SCHEMA = _schema({
    "user_id": _uid("The user id."),
    "password": _text("reset_password: the new password (8+ characters); leave it out for a random one.", 8, 200),
    **{k: {"type": "boolean", "description": f"set_rights: grant (true) or withdraw (false) the right {k}."}
       for k in _RIGHTS},
    "confirm": _CONFIRM,
}, list(_ACCESS_EFFECTS), {
    "set_rights": (["user_id"], list(_RIGHTS)),
    "two_factor_link": (["user_id"], []),
    "reset_password": (["user_id", "confirm"], ["password"]),
    "disable_two_factor": (["user_id", "confirm"], []),
})
ACCESS_SCHEMA["allOf"].append(_when("action", "set_rights", {"anyOf": [{"required": [k]} for k in _RIGHTS]}))

GROUPS_SCHEMA = _schema({
    "name": _text("list: only groups whose name or abbreviation contains this text.", 1, 100),
    "group_id": _uid("The group id."),
    "first_name": _text("create: the group's name.", 1, 100),
    "last_name": _text("create: the second part of the group's name.", 1, 100),
    "name_abbreviation": _text("create: the abbreviation (2-5 characters). delete: the group's abbreviation, as a "
                               "check.", 1, 20),
    "user_ids": _user_ids("add_members, remove_members: the people by user id."),
    "user_id": _uid("set_admin: the member."),
    "admin": {"type": "boolean", "description": "set_admin: true makes the member an administrator of the group, "
                                                "false removes that (the last administrator cannot go)."},
    "device_ids": {"type": "array", "minItems": 1, "maxItems": 100, "uniqueItems": True,
                   "items": _uid("A device user id."), "description": "remove_devices: the devices to detach."},
    "confirm": _CONFIRM,
}, list(_GROUP_EFFECTS), {
    "list": ([], ["name"]),
    "create": (["first_name", "last_name", "name_abbreviation"], []),
    "add_members": (["group_id", "user_ids"], []), "remove_members": (["group_id", "user_ids"], []),
    "set_admin": (["group_id", "user_id", "admin"], []),
    "remove_devices": (["group_id", "device_ids"], []),
    "delete": (["group_id", "name_abbreviation", "confirm"], []),
})

DEVICES_SCHEMA = _schema({
    "name": _text("list: only devices whose name matches. create: the device's name.", 1, 200),
    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 5,
              "description": "list with a name: the most devices to return."},
    "device_id": _uid("The device id."),
    "name_abbreviation": _text("create: the unique short label. delete: the device's abbreviation, as a check.",
                               1, 20),
    "email": _text("create: the contact e-mail (the server makes one up when left out).", 3, 255),
    "serial_number": _text("create: the serial number.", 1, 200),
    "user_id": _uid("remove_user: the user whose access to the device ends."),
    "fields": _fields(_DEVICE_FIELDS, "update: the device fields to change; `people` and `groups` replace the "
                                      "users and groups with access; `datacollector_*` configure the file "
                                      "collection."),
    "host": _text("test_sftp: the SFTP host the ELN connects to.", 1, 255),
    "user": _text("test_sftp: the SFTP user.", 1, 200),
    "authentication": {"enum": ["password", "keyfile"], "description": "test_sftp: how to log in."},
    "key_name": _text("test_sftp: the key file name, for keyfile authentication.", 1, 255),
    "method": {"enum": ["filewatchersftp", "filewatcherlocal"], "description": "test_sftp: the collector method."},
    "metadata": _fields(_METADATA_FIELDS, "save_metadata: the publication metadata to write."),
    "confirm": _CONFIRM,
}, list(_DEVICE_EFFECTS), {
    "list": ([], ["name", "limit"]), "get": (["device_id"], []),
    "create": (["name", "name_abbreviation"], ["email", "serial_number"]),
    "update": (["device_id", "fields"], []),
    "delete": (["device_id", "name_abbreviation", "confirm"], []),
    "remove_user": (["device_id", "user_id"], []),
    "test_sftp": (["device_id", "host", "user"], ["authentication", "key_name", "method"]),
    "local_collectors": ([], []), "get_metadata": (["device_id"], []),
    "save_metadata": (["device_id", "metadata"], []), "sync_metadata": (["device_id"], []),
})

SYSTEM_SCHEMA = _schema({
    "job_id": _uid("restart_job: the id of a job of the `jobs` list."),
    "task": {"enum": _TASKS, "description": "queue_task: the maintenance task to start in the background."},
    "matrix_id": _uid("update_matrix: the id of a feature switch of the `matrices` list."),
    "fields": _fields(_MATRIX_FIELDS, "update_matrix: the feature switch fields to change."),
    "data_types": {"type": "object", "minProperties": 1, "maxProperties": 200,
                   "description": "save_data_types: the whole mapping of spectra layouts to data types (see the "
                                  "layouts the `spectra_layouts` action compares)."},
    "confirm": _CONFIRM,
}, list(_SYSTEM_EFFECTS), {
    "disk_usage": ([], []), "jobs": ([], []), "matrices": ([], []), "spectra_layouts": ([], []),
    "restart_job": (["job_id"], []), "queue_task": (["task"], []),
    "update_matrix": (["matrix_id", "fields"], []),
    "save_data_types": (["data_types", "confirm"], []),
})

LINKS_SCHEMA = _schema({
    "link_id": _uid("update, delete: the id of a link of the list."),
    "label": _LINK_FIELDS["label"] | {"description": "add: the link text."},
    "url": _LINK_FIELDS["url"] | {"description": "add: the address."},
    "position": _LINK_FIELDS["position"] | {"description": "add: the place in the menu."},
    "enabled": _LINK_FIELDS["enabled"] | {"description": "add: whether the link is shown (default true)."},
    "fields": _fields(_LINK_FIELDS, "update: the link fields to change."),
    "confirm": _CONFIRM,
}, list(_LINK_EFFECTS), {
    "list": ([], []), "add": (["label", "url"], ["position", "enabled"]),
    "update": (["link_id", "fields"], []), "delete": (["link_id", "confirm"], []),
})

ONTOLOGIES_SCHEMA = _schema({
    "owl_file": _text("import_terms: the path of an .owl or .xml file in the caller's environment; its name "
                      "without extension names the ontology (chmo, rxno, bao).", 1, 1000),
    "owl_name": {"enum": ["chmo", "rxno", "bao"], "description": "set_terms: the ontology."},
    "enable": {"type": "array", "maxItems": 500, "items": _text("A term id such as CHMO:0000595.", 1, 100),
               "description": "set_terms: term ids to show in the pickers."},
    "disable": {"type": "array", "maxItems": 500, "items": _text("A term id such as CHMO:0000595.", 1, 100),
                "description": "set_terms: term ids to hide."},
    "confirm": _CONFIRM,
}, list(_ONTOLOGY_EFFECTS), {
    "import_terms": (["owl_file", "confirm"], []), "set_terms": (["owl_name"], ["enable", "disable"]),
})
ONTOLOGIES_SCHEMA["allOf"].append(_when("action", "set_terms", {"anyOf": [{"required": ["enable"]},
                                                                           {"required": ["disable"]}]}))

TEMPLATES_SCHEMA = _schema({
    "name": _text("create, change, delete: the predefined template's name.", 1, 100),
    "new_name": _text("change: the new name.", 1, 100),
    **_BODY,
    "element_type": {"type": "string", "pattern": r"^[\w ]{1,60}$",
                     "description": "toolbar, set_toolbar: sample, reaction, wellplate, screen, research_plan, "
                                    "reaction_description, device_description or a generic element's klass name."},
    "groups": {"type": "object", "maxProperties": 50,
               "additionalProperties": {"type": "array", "maxItems": 200, "items": _text("A predefined name.", 1, 100)},
               "description": "set_toolbar: your toolbar for the type, `{'_toolbar': [names], 'MS': [names]}`; it "
                              "replaces the current one."},
    "confirm": _CONFIRM,
}, list(_TEMPLATE_EFFECTS), {
    "create": (["name"], ["text", "ops"]), "change": (["name"], ["new_name", "text", "ops"]),
    "delete": (["name", "confirm"], []),
    "toolbar": (["element_type"], []), "set_toolbar": (["element_type", "groups"], []),
})
TEMPLATES_SCHEMA["allOf"] += [
    _when("action", "create", {"anyOf": [{"required": ["text"]}, {"required": ["ops"]}]}),
    _when("action", "change", {"anyOf": [{"required": ["new_name"]}, {"required": ["text"]},
                                         {"required": ["ops"]}]}),
    {"not": {"required": ["text", "ops"]}},
]


TOOLS = [
    _tool(
        "admin_users",
        "Administer user accounts. `action` find (`name`, optional `types` and `limit`: accounts of any kind whose "
        "name matches; `result` is `[{id, name, initials, type}]`), create (`first_name`, `last_name`, "
        "`name_abbreviation`, `password` of 8+ characters, `email`: a person account; `result` is `{id, name, "
        "first_name, last_name, name_abbreviation, email, type}`; the password stands in the snippet), update (`id`, `fields` among email, first_name, last_name, name_abbreviation, type, "
        "allocated_space, account_active, enable, confirm_user, reconfirm_user; `result` is the account as "
        "stored), lock and unlock (`id`: sets `enable` off or on), delete (`id`, the account's `name_abbreviation` "
        "as a check, `confirm: true`: soft-deletes the account), restore (`name_abbreviation`, optional `user_id` when several deleted accounts share it: brings "
        "a deleted account back; `result` is `{status, message}`), default_space and set_default_space "
        "(`megabytes`: the disk space new users get; `result` is `{default_allocated_space_mb}`). Delete is "
        "destructive, the other writing actions write. " + _NEEDS_ADMIN,
        USERS_SCHEMA, "destructive",
        ("Admin.find_users", "Admin.create_person", "Admin.update_user", "Admin.delete_user", "Admin.restore_user",
         "Admin.default_allocated_space", "Admin.set_default_allocated_space", "ext_admin.user_row",
         "ext_admin.user_record", "ext_admin.plain"),
        render_admin_users),
    _tool(
        "admin_user_access",
        "Change what a user may do or how they log in. `action` set_rights (`user_id` and any of "
        + ", ".join(_RIGHTS) + " as true or false; `result` is `{action, user_id, profile}`), two_factor_link "
        "(`user_id`: `result` is `{user_id, link}`, the link with which the user switches two-factor login on), "
        "reset_password (`user_id`, optional `password` of 8+ characters, else a random one, `confirm: true`; "
        "`result` is `{id, password}` with the NEW password: hand it to the user and do not log it) and "
        "disable_two_factor (`user_id`, `confirm: true`). Reset and disable cannot be undone through the web UI, "
        "so the tool is destructive; set_rights and two_factor_link write. " + _NEEDS_ADMIN,
        ACCESS_SCHEMA, "destructive",
        ("Admin.set_user_rights", "Admin.reset_password", "Admin.disable_two_factor", "Admin.two_factor_enable_link",
         "ext_admin.reset_password", "ext_admin.plain"),
        render_admin_user_access),
    _tool(
        "admin_groups",
        "Administer groups. `action` list (optional `name`: `result` is `[{id, name, name_abbreviation, email, type, "
        "users, admins}]`), create (`first_name`, `last_name`, `name_abbreviation`), add_members and "
        "remove_members (`group_id`, `user_ids`), set_admin (`group_id`, `user_id`, `admin` true or false), "
        "remove_devices (`group_id`, `device_ids`: detaches devices from the group) and delete (`group_id`, the "
        "group's `name_abbreviation` as a check, `confirm: true`: deletes the group with its memberships). Every "
        "writing action but delete answers with the group as it is afterwards (the same row); delete answers "
        "`{action, id}`. Delete is destructive, the other writing actions write. " + _NEEDS_ADMIN,
        GROUPS_SCHEMA, "destructive",
        ("Admin.fetchGroups", "Admin.create_group", "DeviceManager.add_users_to_group_by_id",
         "Admin.remove_users_from_group", "Admin.set_group_admin", "Admin.remove_devices_from",
         "Admin.delete_group", "ext_admin.groups", "ext_admin.group_after", "ext_admin.add_members",
         "ext_admin.remove_members", "ext_admin.set_group_admin", "ext_admin.detach_devices",
         "ext_admin.delete_group", "ext_admin.find_group"),
        render_admin_groups),
    _tool(
        "admin_devices",
        "Administer devices (instruments with their own accounts and data collectors). `action` list (optional "
        "`name`, `limit`) and get (`device_id`): `result` is the device record(s) `{id, name, name_abbreviation, "
        "email, serial_number, account_active, people, groups, datacollector_*, novnc_target, ...}` (the VNC "
        "password and token only as true or false); create (`name`, `name_abbreviation`, optional `email`, "
        "`serial_number`; `result` is the device record); update (`device_id`, `fields`; the record afterwards); "
        "remove_user (`device_id`, `user_id`: ends that user's access); delete (`device_id`, the device's "
        "`name_abbreviation` as a check, `confirm: true`); test_sftp (`device_id`, `host`, `user`: the ELN tries "
        "to log in to the host, `result` is `{status: success|error, message}`; it changes nothing); "
        "local_collectors (the local folders the server collects from); get_metadata (the publication metadata "
        "or null), save_metadata (`device_id`, `metadata`: creates or updates it, and registers the device at "
        "DataCite when the ELN is set up for that) and sync_metadata (`device_id`: pushes the metadata to "
        "DataCite). Delete is destructive, the other writing actions write. " + _NEEDS_ADMIN,
        DEVICES_SCHEMA, "destructive",
        ("Admin.list_devices", "Admin.get_device", "Admin.create_device", "Admin.update_device",
         "Admin.delete_device", "Admin.remove_device_user", "Admin.test_sftp", "Admin.local_collectors",
         "Admin.device_metadata", "Admin.save_device_metadata", "Admin.sync_device_metadata", "ext_admin.devices",
         "ext_admin.device_row", "ext_admin.plain"),
        render_admin_devices),
    _tool(
        "admin_system",
        "Look after the ELN server. `action` disk_usage (`result` is `{percent_used, mb_available}`), jobs (the "
        "waiting or failed background jobs `[{id, queue, run_at, failed_at, attempts, priority, last_error, "
        "...}]`), restart_job (`job_id`: runs one job again in about a minute), queue_task (`task` "
        "collection_restore, install_ketcher2 or rerender_reactions: starts that maintenance task in the "
        "background), matrices (the feature switches `[{id, name, label, enabled, include_ids, exclude_ids, "
        "configs}]`), update_matrix (`matrix_id`, `fields`; `result` is the switch afterwards), spectra_layouts "
        "(the spectra service's layouts and data types) and save_data_types (`data_types`, `confirm: true`: "
        "replaces the whole layout-to-data-type mapping). Save_data_types is destructive; the actions that start "
        "or change something write; the rest read. " + _NEEDS_ADMIN,
        SYSTEM_SCHEMA, "destructive",
        ("Admin.disk_usage", "Admin.jobs", "Admin.restart_job", "Admin.queue_admin_task", "Admin.matrices",
         "Admin.update_matrix", "Admin.save_spectra_data_types", "Spectra.layouts", "Instance.spectra",
         "ext_admin.jobs", "ext_admin.matrix", "ext_admin.plain"),
        render_admin_system),
    _tool(
        "admin_support_links",
        "Edit the ELN's Info & support menu. `action` list (`result` is `[{id, label, url, position, enabled}]`), "
        "add (`label`, `url`, optional `position`, `enabled`; `result` is the link), update (`link_id`, `fields` "
        "among label, url, position, enabled; the link afterwards) and delete (`link_id`, `confirm: true`). Delete "
        "is destructive, add and update write. " + _NEEDS_ADMIN,
        LINKS_SCHEMA, "destructive",
        ("Admin.info_support_links", "Admin.add_info_support_link", "Admin.update_info_support_link",
         "Admin.delete_info_support_link", "ext_admin.plain"),
        render_admin_support_links),
    _tool(
        "admin_ontologies",
        "Maintain the ontologies behind the term pickers (CHMO, RXNO, BAO). `action` import_terms (`owl_file`, a "
        "path in the caller's environment, `confirm: true`: replaces that ontology's terms with those of the "
        "file) and set_terms (`owl_name`, `enable` and `disable` lists of term ids: shows or hides terms; the "
        "ELN's ontology must have its terms imported first, or the call fails rather than empty the term lists). "
        "`result` is `{action, ...}` naming what was done. Import is destructive, set_terms writes. "
        + _NEEDS_ADMIN,
        ONTOLOGIES_SCHEMA, "destructive",
        ("Admin.import_ols_terms", "Admin.set_ols_terms_enabled"),
        render_admin_ontologies),
    _tool(
        "edit_predefined_text_templates",
        "Edit the predefined text templates every user can insert, and your own editor toolbar. `action` create "
        "(`name` and `text` or `ops`), change (`name`, and `new_name`, `text` or `ops`) and delete (`name`, "
        "`confirm: true`) work on the predefined template: `result` is `{id, name, text, ops}` (delete: `{action, "
        "name}`); they need an administrator login or the global text template editor right. toolbar "
        "(`element_type`: `result` is your selection `{_toolbar: [names], ...}`) and set_toolbar (`element_type`, "
        "`groups`: replaces it) are your own settings. Delete is destructive, the other writing actions write.",
        TEMPLATES_SCHEMA, "destructive",
        ("Instance.text_templates", "TextTemplates.create_predefined", "TextTemplates.update_predefined",
         "TextTemplates.delete_predefined", "TextTemplates.toolbar", "TextTemplates.set_toolbar",
         "account.template_data", "account.template_row", "ext_admin.predefined_template"),
        render_edit_predefined_text_templates, needs_admin=False),
]
