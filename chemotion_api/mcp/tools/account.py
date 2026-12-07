"""Account tools (M5.2): the user's own account, affiliations, groups, notifications and text templates."""
from typing import Any

from chemotion_api.mcp.catalog import Tool
from chemotion_api.mcp.data.account import PARTS
from chemotion_api.mcp.render import Snippet, lit
from chemotion_api.mcp.tools.elements import int_id

WORK_PACKAGE = "M5.2"
_IMPORT = ("chemotion_api.mcp.data", "account")
_FLAGS = {"show_external_name": "show_external_name", "show_sample_name": "show_sample_name",
          "show_sample_short_label": "show_sample_short_label", "curation": "curation"}
_MONTH = {"type": "string", "pattern": r"^\d{4}-(0[1-9]|1[0-2])$"}
_PROFILE_KEY = (r"^(layout|layout_detail_[A-Za-z0-9_ ()-]{1,60}|export_selection|computed_props|"
                r"default_structure_editor|filters|inbox_auto|inbox_manual)$")
_NULLABLE_TEXT = {"anyOf": [{"type": "string", "minLength": 1, "maxLength": 255}, {"type": "null"}]}


def _only(*allowed: str) -> dict[str, Any]:
    """Schema part: the object has no property besides these."""
    return {"propertyNames": {"enum": list(allowed)}}


def _when(prop: str, value: Any, then: dict[str, Any]) -> dict[str, Any]:
    return {"if": {"properties": {prop: {"const": value}}, "required": [prop]}, "then": then}


def _any_of_required(*names: str) -> dict[str, Any]:
    return {"anyOf": [{"required": [n]} for n in names]}


# --- get_account --------------------------------------------------------------------------------------------------

def render_get_account(args: dict[str, Any]) -> Snippet:
    """Template of ``get_account``."""
    parts = f", parts={lit(args['parts'])}" if args.get("parts") else ""
    return (Snippet("get_account", "read").add_import(*_IMPORT)
            .assign("result", f"account.get_account(instance{parts})"))


# --- update_account_settings --------------------------------------------------------------------------------------

def render_update_account_settings(args: dict[str, Any]) -> Snippet:
    """Template of ``update_account_settings``."""
    s = Snippet("update_account_settings", "write").add_import(*_IMPORT)
    setting = args["setting"]
    if setting == "display_flag":
        attr = _FLAGS[args["key"]]
        s.assign("profile", "instance.profile()")
        s.add(f"profile.{attr} = {lit(args['value'])}", "profile.save()")
        s.assign("result", f"{{'setting': 'display_flag', 'key': {lit(args['key'])}, 'value': profile.{attr}}}")
    elif setting == "profile_data":
        s.assign("profile", "instance.profile()")
        s.add(f"profile.data[{lit(args['key'])}] = {lit(args['value'])}", "profile.save()")
        s.assign("result", f"account.check_profile_saved(profile, {lit(args['key'])}, {lit(args['value'])})")
    elif setting == "ketcher_options":
        s.add(f"instance.save_ketcher_options({lit(args['value'])})")
        s.assign("result", "{'setting': 'ketcher_options', 'value': instance.ketcher_options()}")
    elif setting == "short_label_counter":
        s.assign("result", f"account.set_counter(instance, {lit(args['key'])}, {lit(args['value'])})")
    elif setting == "reaction_short_label":
        s.add(f"instance.set_reaction_short_label({lit(args['prefix'])}, {lit(args['count'])})")
        s.assign("result", f"{{'setting': 'reaction_short_label', 'prefix': {lit(args['prefix'])}, "
                           f"'count': {lit(args['count'])}}}")
    else:
        ids = lit(args["collection_ids"])
        s.assign("root", "instance.get_root_collection()")
        s.assign("targets", f"[collections.find_own(root, id=i) for i in {ids}]")
        s.add_import("chemotion_api.mcp.data", "collections")
        s.assign("inventories", f"instance.set_inventory_label({lit(args['prefix'])}, {lit(args['name'])}, "
                                f"{lit(args['counter'])}, *targets)")
        s.assign("result", f"account.inventory_label_result(inventories, {ids}, {lit(args['prefix'])}, "
                           f"{lit(args['name'])}, {lit(args['counter'])})")
    return s


_SETTINGS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "setting": {"enum": ["display_flag", "profile_data", "ketcher_options", "short_label_counter",
                             "reaction_short_label", "inventory_label"],
                    "description": "Which setting to change (one per call)."},
        "key": {"type": "string", "maxLength": 100,
                "description": "display_flag: show_external_name, show_sample_name, show_sample_short_label or "
                               "curation. profile_data: a stored key (see the tool description). "
                               "short_label_counter: the counter name, e.g. samples, reactions, wellplates."},
        "value": {"description": "display_flag: true or false (curation: 1 or 2). profile_data: the value of the "
                                 "key. ketcher_options: the whole settings object. short_label_counter: the "
                                 "number the counter is set to (the next label gets value + 1)."},
        "prefix": {"type": "string", "minLength": 1, "maxLength": 20,
                   "description": "reaction_short_label: the prefix after your initials (e.g. 'R'). "
                                  "inventory_label: the prefix of the inventory labels."},
        "count": {"type": "integer", "minimum": 0, "maximum": 100000000,
                  "description": "reaction_short_label: the counter of your reaction labels."},
        "name": {"type": "string", "minLength": 1, "maxLength": 100,
                 "description": "inventory_label: the name of the inventory."},
        "counter": {"type": "integer", "minimum": 0, "maximum": 100000000,
                    "description": "inventory_label: the number the inventory labels count on from."},
        "collection_ids": {"type": "array", "minItems": 1, "maxItems": 100, "items": int_id("An own collection."),
                           "description": "inventory_label: the own collections that get the label."},
    },
    "required": ["setting"],
    "additionalProperties": False,
    "allOf": [
        _when("setting", "display_flag", {"required": ["key", "value"],
                                         **_only("setting", "key", "value"),
                                         "properties": {"key": {"enum": list(_FLAGS)}}}),
        _when("key", "curation", {"properties": {"value": {"type": "integer", "minimum": 1, "maximum": 2}}}),
        {"if": {"properties": {"setting": {"const": "display_flag"}, "key": {"enum": [
            "show_external_name", "show_sample_name", "show_sample_short_label"]}}, "required": ["setting", "key"]},
         "then": {"properties": {"value": {"type": "boolean"}}}},
        _when("setting", "profile_data", {"required": ["key", "value"], **_only("setting", "key", "value"),
                                         "properties": {"key": {"pattern": _PROFILE_KEY}}}),
        {"if": {"properties": {"setting": {"const": "profile_data"},
                               "key": {"enum": ["inbox_auto", "inbox_manual"]}}, "required": ["setting", "key"]},
         "then": {"properties": {"value": {"type": "boolean"}}}},
        {"if": {"properties": {"setting": {"const": "profile_data"},
                               "key": {"const": "default_structure_editor"}}, "required": ["setting", "key"]},
         "then": {"properties": {"value": {"type": "string", "minLength": 1, "maxLength": 100}}}},
        {"if": {"properties": {"setting": {"const": "profile_data"},
                               "key": {"not": {"enum": ["inbox_auto", "inbox_manual",
                                                        "default_structure_editor"]}}},
                "required": ["setting", "key"]},
         "then": {"properties": {"value": {"type": "object"}}}},
        _when("setting", "ketcher_options", {"required": ["value"], **_only("setting", "value"),
                                            "properties": {"value": {"type": "object", "maxProperties": 100}}}),
        _when("setting", "short_label_counter",
              {"required": ["key", "value"], **_only("setting", "key", "value"),
               "properties": {"key": {"pattern": r"^[A-Za-z0-9_]{1,60}$"},
                              "value": {"type": "integer", "minimum": 0, "maximum": 100000000}}}),
        _when("setting", "reaction_short_label", {"required": ["prefix", "count"],
                                                 **_only("setting", "prefix", "count")}),
        _when("setting", "inventory_label", {"required": ["prefix", "name", "counter", "collection_ids"],
                                            **_only("setting", "prefix", "name", "counter", "collection_ids")}),
    ],
}


# --- edit_affiliations --------------------------------------------------------------------------------------------

_AFF_ARGS = {"organization": "organization", "country": "country", "department": "department", "group": "group",
             "from": "from_", "to": "to"}


def render_edit_affiliations(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_affiliations``."""
    action = args["action"]
    kwargs = ", ".join(f"{py}={lit(args[k])}" for k, py in _AFF_ARGS.items() if k in args and k != "organization")
    if action == "delete":
        s = Snippet("edit_affiliations", "destructive",
                    f"deletes affiliation {args['id']} of your account (the shared organisation record "
                    "stays).")
    else:
        s = Snippet("edit_affiliations", "write")
    s.add_import(*_IMPORT)
    s.assign("person", "instance.get_user()")
    if action == "add":
        org = lit(args["organization"])
        s.assign("affiliation", f"person.add_affiliation({org}{', ' + kwargs if kwargs else ''})")
        s.assign("result", "account.affiliation_row(affiliation)")
    elif action == "change":
        parts = ([f"organization={lit(args['organization'])}"] if "organization" in args else []) + \
                ([kwargs] if kwargs else [])
        s.assign("affiliation", f"person.update_affiliation({lit(args['id'])}, {', '.join(parts)})")
        s.assign("result", "account.affiliation_row(affiliation)")
    else:
        s.add(f"person.delete_affiliation({lit(args['id'])})")
        s.assign("result", f"{{'action': 'delete', 'id': {lit(args['id'])}}}")
    return s


# --- edit_group ---------------------------------------------------------------------------------------------------

def _members(args: dict[str, Any]) -> str:
    return f"account.resolve_users(instance, ids={lit(args.get('user_ids'))}, names={lit(args.get('user_names'))})"


def render_edit_group(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_group``."""
    action = args["action"]
    if action == "delete":
        s = Snippet("edit_group", "destructive",
                    f"deletes group {args['group_id']} and its memberships; the web UI cannot bring it back.")
    else:
        s = Snippet("edit_group", "write")
    s.add_import(*_IMPORT)
    s.assign("person", "instance.get_user()")
    if action == "create":
        email = f", email={lit(args['email'])}" if "email" in args else ""
        s.assign("members", _members(args))
        s.assign("created", f"person.create_group({lit(args['first_name'])}, {lit(args['last_name'])}, "
                            f"{lit(args['name_abbreviation'])}{email}, users=members)")
        s.assign("result", "account.group_row(account.find_group(person, created.id))")
        return s
    gid = lit(args["group_id"])
    s.assign("group", f"account.find_group(person, {gid})")
    if action == "delete":
        s.add("group.delete()")
        s.assign("result", f"{{'action': 'delete', 'group_id': {gid}}}")
        return s
    s.assign("members", _members(args))
    if action == "add_members":
        s.add("group.add_users_by_id(*members)")
    elif action == "remove_members":
        s.add("account.change_members(group, members, 'remove')")
        s.assign("result", f"account.group_after_removal(person, {gid})")
        return s
    else:
        how = "promote" if args["admin"] else "demote"
        s.add(f"account.change_members(group, members, {lit(how)})")
    s.assign("result", f"account.group_row(account.find_group(person, {gid}))")
    return s


_USERS = {
    "user_ids": {"type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": True,
                 "items": int_id("A user id."), "description": "People by user id."},
    "user_names": {"type": "array", "minItems": 1, "maxItems": 50, "uniqueItems": True,
                   "items": {"type": "string", "minLength": 1, "maxLength": 100},
                   "description": "People by exact full name (must match exactly one person the ELN's name search finds)."},
}


# --- notifications ------------------------------------------------------------------------------------------------

def render_list_notifications(args: dict[str, Any]) -> Snippet:
    """Template of ``list_notifications``."""
    opts = (f"{lit(args.get('status', 'unread'))}, limit={lit(args.get('limit', 50))}, "
            f"with_channels={lit(args.get('with_channels', True))}")
    return (Snippet("list_notifications", "read").add_import(*_IMPORT)
            .assign("result", f"account.notifications(instance, {opts})"))


def render_update_notifications(args: dict[str, Any]) -> Snippet:
    """Template of ``update_notifications``."""
    s = Snippet("update_notifications", "write")
    action = args["action"]
    if action in ("ack", "archive"):
        s.assign("done", f"instance.acknowledge_notifications({lit(args['ids'])}, archive={lit(action == 'archive')})")
        s.assign("result", f"{{'action': {lit(action)}, 'ids': [n['id'] for n in done], "
                           "'is_ack': [n['is_ack'] for n in done]}")
    else:
        s.assign("done", f"instance.set_channel_subscription({lit(args['channel_id'])}, "
                         f"{lit(action == 'subscribe')})")
        s.assign("result", f"{{'action': {lit(action)}, **done}}")
    return s


# --- text templates -----------------------------------------------------------------------------------------------

def render_list_text_templates(args: dict[str, Any]) -> Snippet:
    """Template of ``list_text_templates``."""
    name = f", name={lit(args['name'])}" if "name" in args else ""
    return (Snippet("list_text_templates", "read").add_import(*_IMPORT)
            .assign("result", f"account.text_templates(instance, {lit(args.get('scope', 'all'))}{name})"))


def render_edit_text_template(args: dict[str, Any]) -> Snippet:
    """Template of ``edit_text_template``."""
    action = args["action"]
    if action == "delete":
        s = Snippet("edit_text_template", "destructive",
                    f"deletes your personal text template {args['id']}; the web UI cannot bring it back.")
    else:
        s = Snippet("edit_text_template", "write")
    s.add_import(*_IMPORT)
    s.assign("templates", "instance.text_templates()")
    data = f"account.template_data(text={lit(args.get('text'))}, ops={lit(args.get('ops'))})"
    if action == "add":
        s.assign("template", f"templates.create_personal({lit(args['name'])}, {data})")
        s.assign("result", "account.template_row(template)")
        return s
    s.assign("template", f"account.find_personal(templates, {lit(args['id'])})")
    if action == "delete":
        s.add("templates.delete_personal(template)")
        s.assign("result", f"{{'action': 'delete', 'id': {lit(args['id'])}}}")
        return s
    if "name" in args:
        s.add(f"template.name = {lit(args['name'])}")
    if "text" in args or "ops" in args:
        s.add(f"template.data = {data}")
    s.assign("saved", "templates.update_personal(template)")
    s.assign("result", "account.template_row(saved)")
    return s


_TEMPLATE_BODY = {
    "text": {"type": "string", "minLength": 1, "maxLength": 20000, "description": "The template as plain text."},
    "ops": {"type": "array", "minItems": 1, "maxItems": 500, "items": {"type": "object"},
            "description": "The template as Quill delta operations, e.g. [{'insert': 'text'}]."},
}


TOOLS = [
    Tool(
        name="get_account",
        description=(
            "Read the user's own account. `result` is the identity and counters `{id, email, first_name, "
            "last_name, initials, user_type, reaction_name_prefix, samples_count, reactions_count, counters "
            "(next short-label numbers), layout, matrix, generic_admin, confirmed_at, current_sign_in_at, "
            "is_templates_moderator, molecule_editor, account_active}` plus one key per requested part: `profile` "
            "(`{show_external_name, show_sample_name, show_sample_short_label, curation, data, "
            "structure_templates}`, where `data` holds the list layouts and editor settings and the long ontology "
            "term lists are reduced to `{entries: n}`), `affiliations` (`[{id, organization, department, group, "
            "country, from, to}]`), `groups` (`[{id, name, name_abbreviation, users, admins}]`), `labels` (the "
            "labels you can set), `security` (`{two_factor_enabled, api_tokens: [{id, name, expires_at, "
            "revoked}]}`; no token value, password or secret is ever returned), `ketcher` (your structure editor "
            "settings) and `inventory` (`{inventories: [{inventory_id, inventory, collections}], "
            "collections_without_inventory}`). Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "parts": {"type": "array", "items": {"enum": list(PARTS)}, "uniqueItems": True,
                          "maxItems": len(PARTS), "description": "What to add to the identity: " + ", ".join(PARTS)
                                                                 + "."},
            },
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("account.get_account", "Instance.get_user", "Instance.profile", "Instance.get_affiliations",
               "Person.get_groups", "Instance.get_user_labels", "Instance.two_factor_enabled",
               "Instance.api_tokens", "Instance.ketcher_options", "Instance.inventory_collections"),
        render=render_get_account,
    ),
    Tool(
        name="update_account_settings",
        description=(
            "Change one setting of the user's own account per call. `setting` picks it: `display_flag` (`key` "
            "show_external_name, show_sample_name or show_sample_short_label with `value` true/false, or curation "
            "with 1 or 2: what the sample lists show); `profile_data` (`key` one of the data keys the ELN stores: "
            "layout, layout_detail_<element type>, export_selection, computed_props, default_structure_editor, "
            "filters, inbox_auto, inbox_manual; an object is merged into the stored one and the tool fails when "
            "the ELN did not store the value); `ketcher_options` (`value` is the whole structure editor settings "
            "object and replaces the stored one); `short_label_counter` (`key` a counter of get_account, `value` "
            "the number the next short label counts on from; going backwards can repeat existing labels); "
            "`reaction_short_label` (`prefix`, `count`); `inventory_label` (`prefix`, `name`, `counter`, "
            "`collection_ids` of own collections: their inventory samples get labels `<prefix>-<n>`). `result` is "
            "a small dict naming what was written. Writes the user's own settings only; the password, "
            "two-factor login and API tokens are not touched."),
        input_schema=_SETTINGS_SCHEMA,
        effect="write", work_package=WORK_PACKAGE,
        calls=("Instance.profile", "Profile.save", "account.check_profile_saved", "Instance.save_ketcher_options",
               "Instance.ketcher_options", "account.set_counter", "Instance.set_reaction_short_label",
               "Instance.get_root_collection", "collections.find_own", "Instance.set_inventory_label",
               "account.inventory_label_result"),
        render=render_update_account_settings,
    ),
    Tool(
        name="edit_affiliations",
        description=(
            "Add, change or delete one of the user's own affiliations. `add` needs `organization` (optional "
            "department, group, country and the period `from`/`to` as 'YYYY-MM'); `change` takes the affiliation "
            "`id` and the fields to replace (a field left out keeps its value; null clears department, group or "
            "country; the ELN cannot clear a period, only replace it); `delete` takes the `id` and needs "
            "`confirm: true`. `result` is the affiliation `{id, organization, department, group, country, from, "
            "to}` (a deletion: `{action, id}`). Writes the user's own affiliations; the organisation record is "
            "shared, so an equal one is reused."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["add", "change", "delete"], "description": "What to do."},
                "id": int_id("Id of the affiliation (from get_account parts affiliations); change and delete."),
                "organization": {"type": "string", "minLength": 1, "maxLength": 255,
                                 "description": "The organisation."},
                "department": dict(_NULLABLE_TEXT, description="The department (null clears it on change)."),
                "group": dict(_NULLABLE_TEXT, description="The working group (null clears it on change)."),
                "country": dict(_NULLABLE_TEXT, description="The country name, e.g. 'Germany' (null clears it)."),
                "from": dict(_MONTH, description="First month, 'YYYY-MM'."),
                "to": dict(_MONTH, description="Last month, 'YYYY-MM'."),
                "confirm": {"const": True, "description": "Must be true for action delete."},
            },
            "required": ["action"],
            "additionalProperties": False,
            "allOf": [
                _when("action", "add", {"required": ["organization"],
                                        "properties": {"department": {"type": "string"}, "group": {"type": "string"},
                                                       "country": {"type": "string"}},
                                        **_only("action", "organization", "department", "group", "country", "from",
                                                "to")}),
                _when("action", "change", {"required": ["id"], **_any_of_required(
                    "organization", "department", "group", "country", "from", "to"),
                    **_only("action", "id", "organization", "department", "group", "country", "from", "to")}),
                _when("action", "delete", {"required": ["id", "confirm"], **_only("action", "id", "confirm")}),
            ],
        },
        effect="destructive", work_package=WORK_PACKAGE,
        calls=("Instance.get_user", "User.add_affiliation", "User.update_affiliation", "User.delete_affiliation",
               "account.affiliation_row"),
        render=render_edit_affiliations,
    ),
    Tool(
        name="edit_group",
        description=(
            "Create a group, change who is in it or who administers it, or delete it. `create` takes "
            "`first_name`, `last_name`, `name_abbreviation` (the ELN shows `first_name last_name` as the group "
            "name), optional `email` and further members; you are always a member and administrator. "
            "`add_members` and `remove_members` take `group_id` and people (`user_ids` or exact `user_names`); "
            "`set_admin` makes the people administrators (`admin` true) or ordinary members (false; the last "
            "administrator cannot be demoted); `delete` removes the group and needs `confirm: true`. You must "
            "administrate the group, except that you may remove yourself. `result` is the group `{id, name, "
            "name_abbreviation, users, admins}` (a deletion: `{action, group_id}`; after removing yourself: "
            "`{id, left: true}`). Writes the group; adding "
            "people gives them what is shared with the group."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["create", "add_members", "remove_members", "set_admin", "delete"],
                           "description": "What to do."},
                "group_id": int_id("Id of the group (from get_account parts groups)."),
                "first_name": {"type": "string", "minLength": 1, "maxLength": 100,
                               "description": "create: first part of the group name."},
                "last_name": {"type": "string", "minLength": 1, "maxLength": 100,
                              "description": "create: second part of the group name."},
                "name_abbreviation": {"type": "string", "minLength": 2, "maxLength": 5,
                                      "description": "create: short unique abbreviation, 2 to 5 characters."},
                "email": {"type": "string", "minLength": 3, "maxLength": 255, "description": "create: contact address."},
                **_USERS,
                "admin": {"type": "boolean", "description": "set_admin: true makes the people administrators, "
                                                            "false makes them ordinary members."},
                "confirm": {"const": True, "description": "Must be true for action delete."},
            },
            "required": ["action"],
            "additionalProperties": False,
            "allOf": [
                _when("action", "create", {"required": ["first_name", "last_name", "name_abbreviation"],
                                           **_only("action", "first_name", "last_name", "name_abbreviation", "email",
                                                   "user_ids", "user_names")}),
                _when("action", "add_members", {"required": ["group_id"], **_any_of_required("user_ids", "user_names"),
                                               **_only("action", "group_id", "user_ids", "user_names")}),
                _when("action", "remove_members", {"required": ["group_id"],
                                                  **_any_of_required("user_ids", "user_names"),
                                                  **_only("action", "group_id", "user_ids", "user_names")}),
                _when("action", "set_admin", {"required": ["group_id", "admin"],
                                             **_any_of_required("user_ids", "user_names"),
                                             **_only("action", "group_id", "admin", "user_ids", "user_names")}),
                _when("action", "delete", {"required": ["group_id", "confirm"],
                                          **_only("action", "group_id", "confirm")}),
            ],
        },
        effect="destructive", work_package=WORK_PACKAGE,
        calls=("Instance.get_user", "Person.create_group", "account.resolve_users", "account.find_group",
               "account.group_row", "Group.add_users_by_id", "account.change_members",
               "Group.delete", "account.group_after_removal"),
        render=render_edit_group,
    ),
    Tool(
        name="list_notifications",
        description=(
            "List the user's own notifications and the channels the user can subscribe to. `result` is "
            "`{notifications: [{id, subject, text, status, is_ack, channel_type, sender, created_at, content}], "
            "total, channels: [{id, subject, msg_template, subscribed}]}`, newest first; `status` is unread, read "
            "or archived, `total` counts all of that status, `subscribed` is null where the ELN cannot tell "
            "(ELN 4.0.2 cannot). Changes nothing the user could see as a change except that the ELN itself marks "
            "silent notifications and those of channel type 5 as read when it lists them (they are still "
            "returned as unread this once)."),
        input_schema={
            "type": "object",
            "properties": {
                "status": {"enum": ["unread", "read", "archived", "all"], "default": "unread",
                           "description": "Which notifications to list."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50,
                          "description": "At most this many (the newest)."},
                "with_channels": {"type": "boolean", "default": True,
                                  "description": "Also list the channels and the subscriptions."},
            },
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("account.notifications", "Instance.notifications", "Instance.notification_channels"),
        render=render_list_notifications,
    ),
    Tool(
        name="update_notifications",
        description=(
            "Change the user's own notifications or channel subscriptions. `ack` marks the notifications `ids` as "
            "read, `archive` archives them (the web UI cannot un-archive), `subscribe` and `unsubscribe` take "
            "`channel_id` (ids from list_notifications). `result` is `{action, ids, is_ack}` for notifications "
            "(it fails naming ids that are not the user's) or `{action, channel_id, subscribed}`; subscribing "
            "twice or leaving a channel that is not subscribed is refused by the ELN with a server error. "
            "Writes the user's own notification state; nothing is sent to anybody else."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["ack", "archive", "subscribe", "unsubscribe"], "description": "What to do."},
                "ids": {"type": "array", "minItems": 1, "maxItems": 200, "uniqueItems": True,
                        "items": int_id("A notification id."), "description": "ack, archive: the notifications."},
                "channel_id": int_id("subscribe, unsubscribe: the channel."),
            },
            "required": ["action"],
            "additionalProperties": False,
            "allOf": [
                {"if": {"properties": {"action": {"enum": ["ack", "archive"]}}, "required": ["action"]},
                 "then": {"required": ["ids"], **_only("action", "ids")}},
                {"if": {"properties": {"action": {"enum": ["subscribe", "unsubscribe"]}}, "required": ["action"]},
                 "then": {"required": ["channel_id"], **_only("action", "channel_id")}},
            ],
        },
        effect="write", work_package=WORK_PACKAGE,
        calls=("Instance.acknowledge_notifications", "Instance.set_channel_subscription"),
        render=render_update_notifications,
    ),
    Tool(
        name="list_text_templates",
        description=(
            "List text templates: the user's personal ones and the lab's predefined ones. `result` is "
            "`{personal: [{id, name, text, ops}], predefined: ...}` for the scopes asked; the predefined ones "
            "are `{names: [...]}` (they can be many) unless `name` is given, then a list with that template in "
            "full `{id, name, text, ops}` (empty when there is none); `name` also filters the personal "
            "templates. `ops` is the Quill delta that rich-text fields take. Changes nothing."),
        input_schema={
            "type": "object",
            "properties": {
                "scope": {"enum": ["personal", "predefined", "all"], "default": "all",
                          "description": "Which templates to list."},
                "name": {"type": "string", "minLength": 1, "maxLength": 255,
                         "description": "Exact template name: fetch that predefined template in full, filter "
                                        "the personal ones."},
            },
            "additionalProperties": False,
        },
        effect="read", work_package=WORK_PACKAGE,
        calls=("account.text_templates", "Instance.text_templates", "TextTemplates.personal",
               "TextTemplates.predefined_names", "TextTemplates.predefined"),
        render=render_list_text_templates,
    ),
    Tool(
        name="edit_text_template",
        description=(
            "Add, change or delete one of the user's own personal text templates. `add` takes `name` and the "
            "body as `text` (plain) or `ops` (Quill delta); `change` takes the template `id` and a new `name` "
            "and/or body (a body replaces the old one); `delete` takes the `id` and needs `confirm: true`. "
            "`result` is the template `{id, name, text, ops}` (a deletion: `{action, id}`). Writes the user's "
            "personal templates only (predefined ones need an administrator and are not covered); a name that "
            "the user already has is refused."),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"enum": ["add", "change", "delete"], "description": "What to do."},
                "id": int_id("Id of the personal template (from list_text_templates); change and delete."),
                "name": {"type": "string", "minLength": 1, "maxLength": 255, "description": "Template name."},
                **_TEMPLATE_BODY,
                "confirm": {"const": True, "description": "Must be true for action delete."},
            },
            "required": ["action"],
            "additionalProperties": False,
            "allOf": [
                _when("action", "add", {"required": ["name"], "oneOf": [{"required": ["text"]}, {"required": ["ops"]}],
                                        **_only("action", "name", "text", "ops")}),
                _when("action", "change", {"required": ["id"], "not": {"required": ["text", "ops"]},
                                           **_any_of_required("name", "text", "ops"),
                                           **_only("action", "id", "name", "text", "ops")}),
                _when("action", "delete", {"required": ["id", "confirm"], **_only("action", "id", "confirm")}),
            ],
        },
        effect="destructive", work_package=WORK_PACKAGE,
        calls=("Instance.text_templates", "TextTemplates.create_personal", "TextTemplates.update_personal",
               "TextTemplates.delete_personal", "account.template_data", "account.template_row",
               "account.find_personal"),
        render=render_edit_text_template,
    ),
]
