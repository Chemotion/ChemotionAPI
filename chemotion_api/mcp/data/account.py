"""Plain-data helpers for the account tools (M5.2): the user's profile, groups, affiliations, notifications and
text templates."""
from __future__ import annotations

from typing import Any

from chemotion_api import Instance
from chemotion_api.mcp.data.common import plain
from chemotion_api.notifications import message_text
from chemotion_api.profile import Profile
from chemotion_api.text_templates import TextTemplate, TextTemplates
from chemotion_api.user import Affiliation, Group, Person

#: Profile data keys that hold the ontology term lists of the dataset editors (hundreds of entries).
_BULKY = ('chmo', 'rxno', 'bao')
_STATUS: dict[Any, str] = {0: 'unread', 1: 'read', 2: 'archived'}
PARTS = ('profile', 'affiliations', 'groups', 'labels', 'security', 'ketcher', 'inventory')


def affiliation_row(aff: Affiliation) -> dict[str, Any]:
    """``{'id', 'organization', 'department', 'group', 'country', 'from', 'to'}``; ``from`` and ``to`` are
    ``'YYYY-MM'`` or ``None``."""
    return {'id': aff.id, 'organization': aff.organization, 'department': aff.department, 'group': aff.group,
            'country': aff.country, 'from': (aff.from_date or '')[:7] or None, 'to': (aff.to_date or '')[:7] or None}


def group_row(group: Group) -> dict[str, Any]:
    """``{'id', 'name', 'name_abbreviation', 'users', 'admins'}`` of a group; users and admins are
    ``{'id', 'name', 'initials', 'type'}``."""
    return {'id': group.id, 'name': group.first_name, 'name_abbreviation': group.initials,
            'users': plain(group.users), 'admins': plain(group.admins)}


def find_group(person: Person, group_id: int) -> Group:
    """The group ``group_id`` the user belongs to or administrates.

    :raises LookupError: if there is none.
    """
    for group in person.get_groups():
        if group.id == group_id:
            return group
    raise LookupError(f'You are not in a group with id {group_id}.')


def group_after_removal(person: Person, group_id: int) -> dict[str, Any]:
    """:func:`group_row` of the group after members were removed, or ``{'id', 'left': True}`` when the user removed
    themselves and so no longer sees the group."""
    try:
        return group_row(find_group(person, group_id))
    except LookupError:
        return {'id': group_id, 'left': True}


def resolve_users(instance: Instance, ids: list[int] | None = None, names: list[str] | None = None) -> list[int]:
    """User ids from ids and from names. A name is matched exactly (case ignored) against the full name of
    the people the ELN's name search finds for it (a prefix search of first, last and full names that
    returns at most a few people; abbreviations are not searched).

    :raises LookupError: if a name matches nobody or more than one person (the message lists the candidates).
    """
    found: list[int | None] = list(ids or [])
    for name in names or []:
        people = instance.find_user_by_name(name)
        exact = [p for p in people if name.lower() == str(p.name).lower()]
        if len(exact) != 1:
            seen = ', '.join(f'{p.name} ({p.initials}, id {p.id})' for p in people) or 'nobody'
            raise LookupError(f'{name!r} does not name exactly one person; the ELN found: {seen} (its name '
                              'search returns only the first few people whose names start with it). Use user_ids.')
        found.append(exact[0].id)
    return [i for i in dict.fromkeys(found) if i is not None]


def profile_row(profile: Profile) -> dict[str, Any]:
    """The profile as plain data: the display flags, ``data`` (the ontology term lists replaced by
    ``{'entries': n}``) and the structure templates without their server paths."""
    data = {k: ({'entries': len(v)} if k in _BULKY and isinstance(v, list) else plain(v))
            for k, v in profile.data.items()}
    templates = [{'name': t.get('name'), 'props': {k: v for k, v in (t.get('props') or {}).items() if k != 'path'}}
                 for t in profile.structure_templates]
    return {'show_external_name': profile.show_external_name, 'show_sample_name': profile.show_sample_name,
            'show_sample_short_label': profile.show_sample_short_label, 'curation': profile.curation,
            'data': data, 'structure_templates': plain(templates)}


def inventory_rows(instance: Instance) -> dict[str, Any]:
    """Inventories of the user: ``{'inventories': [{inventory_id, inventory, collections: [{id, label}]}],
    'collections_without_inventory': n}``."""
    inventories, bare = [], 0
    for entry in instance.inventory_collections():
        if entry.get('inventory_id') is None:
            bare += len(entry.get('collections') or [])
            continue
        inventories.append({'inventory_id': entry['inventory_id'], 'inventory': plain(entry.get('inventory')),
                            'collections': [{'id': c['id'], 'label': c['label']} for c in entry['collections']]})
    return {'inventories': inventories, 'collections_without_inventory': bare}


def get_account(instance: Instance, parts: list[str] | None = None) -> dict[str, Any]:
    """The user's own account: identity and counters, plus the requested ``parts`` (see :data:`PARTS`).

    ``security`` holds whether two-factor login is on and the names, ids and expiry of the API tokens, never a
    token. No password or secret is read.
    """
    user = instance.get_user()
    keys = ('id', 'email', 'first_name', 'last_name', 'initials', 'user_type', 'reaction_name_prefix',
            'samples_count', 'reactions_count', 'counters', 'layout', 'matrix', 'generic_admin', 'confirmed_at',
            'current_sign_in_at', 'is_templates_moderator', 'molecule_editor', 'account_active')
    out: dict[str, Any] = {k: plain(getattr(user, k, None)) for k in keys}
    for part in parts or []:
        if part == 'profile':
            out['profile'] = profile_row(instance.profile())
        elif part == 'affiliations':
            out['affiliations'] = [affiliation_row(a) for a in instance.get_affiliations()]
        elif part == 'groups':
            out['groups'] = [group_row(g) for g in user.get_groups()] if isinstance(user, Person) else []
        elif part == 'labels':
            out['labels'] = [{'id': x.id, 'title': x.title, 'color': x.color, 'description': x.description,
                              'access_level': x.access_level} for x in instance.get_user_labels()]
        elif part == 'security':
            out['security'] = {'two_factor_enabled': instance.two_factor_enabled(),
                               'api_tokens': [{'id': t.id, 'name': t.name, 'expires_at': t.expires_at,
                                               'revoked': t.revoked} for t in instance.api_tokens()]}
        elif part == 'ketcher':
            out['ketcher'] = plain(instance.ketcher_options())
        elif part == 'inventory':
            out['inventory'] = inventory_rows(instance)
    return out


def check_profile_saved(profile: Profile, key: str, value: Any) -> dict[str, Any]:
    """After ``profile.save()``: ``{'setting': 'profile_data', 'key', 'value'}`` with the stored value.

    The ELN keeps only the data keys it declares and drops the rest without an error, and merges a dict into
    the stored one.

    :raises ValueError: if the stored value does not hold what was sent.
    """
    stored = profile.data.get(key)
    held = _layout_contains(stored, value) if key == 'layout' or key.startswith('layout_') else _contains(stored, value)
    if not held:
        raise ValueError(f'The ELN did not store profile data {key!r} as sent (it keeps {stored!r}); only the '
                         'keys named in the tool description are stored.')
    return {'setting': 'profile_data', 'key': key, 'value': plain(stored)}


def _layout_contains(stored: Any, sent: Any) -> bool:
    """Whether a layout was stored. The ELN renumbers a layout when it is read (visible entries 1..n, hidden ones
    -1..-n), so only the entries and whether each is visible are compared, not the positions."""
    if not isinstance(sent, dict) or not isinstance(stored, dict):
        return _contains(stored, sent)

    def visible(v: Any) -> bool:
        return isinstance(v, (int, float)) and v > 0

    return all(k in stored and visible(stored[k]) == visible(v) for k, v in sent.items())


def _contains(stored: Any, sent: Any) -> bool:
    if isinstance(sent, dict):
        return isinstance(stored, dict) and all(k in stored and _contains(stored[k], v) for k, v in sent.items())
    return bool(stored == sent)


def set_counter(instance: Instance, key: str, value: int) -> dict[str, Any]:
    """Set the counter ``key`` (``'samples'``, ``'reactions'``, ...) of the user's next short label.

    :raises LookupError: if the user has no such counter (it appears with the first record of that type).
    """
    counters = dict(getattr(instance.get_user(), 'counters', None) or {})
    if key not in counters:
        raise LookupError(f'No counter {key!r}; yours are: {", ".join(sorted(counters))}.')
    instance.set_short_label_counter(key, value)
    now = (getattr(instance.get_user(), 'counters', None) or {}).get(key)
    return {'setting': 'short_label_counter', 'key': key, 'was': plain(counters[key]), 'value': plain(now)}


def inventory_label_result(inventories: list[dict[str, Any]], collection_ids: list[int], prefix: str, name: str,
                           counter: int) -> dict[str, Any]:
    """The small result of ``set_inventory_label``: what was sent and the inventory ids the collections now have."""
    ids: dict[int, Any] = {c['id']: e.get('inventory_id') for e in inventories for c in e.get('collections') or []}
    return {'setting': 'inventory_label', 'prefix': prefix, 'name': name, 'counter': counter,
            'collections': [{'id': i, 'inventory_id': ids.get(i)} for i in collection_ids]}


def notification_row(message: dict[str, Any]) -> dict[str, Any]:
    """``{'id', 'subject', 'text', 'status', 'is_ack', 'channel_type', 'sender', 'created_at', 'content'}``;
    ``status`` is unread, read or archived."""
    return {'id': message['id'], 'subject': message.get('subject'), 'text': message_text(message),
            'status': _STATUS.get(message.get('is_ack'), 'unknown'),
            'is_ack': message.get('is_ack'), 'channel_type': message.get('channel_type'),
            'sender': message.get('sender_name'), 'created_at': message.get('created_at'),
            'content': plain(message.get('content'))}


def notifications(instance: Instance, status: str = 'unread', limit: int = 50,
                  with_channels: bool = True) -> dict[str, Any]:
    """``{'notifications': [...], 'total': n, 'channels': [...]}``: the newest ``limit`` notifications in the
    state ``status`` (unread, read, archived, all), and the channels with ``subscribed`` true, false or null (the
    ELN cannot tell)."""
    states = {'unread': 0, 'read': 1, 'archived': 2, 'all': 9}
    rows = instance.notifications(states[status])
    out: dict[str, Any] = {'notifications': [notification_row(m) for m in rows[:limit]], 'total': len(rows)}
    if with_channels:
        out['channels'] = plain(instance.notification_channels())
    return out


def template_row(template: TextTemplate) -> dict[str, Any]:
    """``{'id', 'name', 'text', 'ops'}`` of a text template; ``ops`` is the Quill delta."""
    return {'id': template.id, 'name': template.name, 'text': template.text, 'ops': plain(template.ops)}


def text_templates(instance: Instance, scope: str = 'all', name: str | None = None) -> dict[str, Any]:
    """``{'personal': [...], 'predefined': [...]}`` for the scopes asked.

    Personal templates come in full (filtered by exact ``name``). The predefined ones are listed as
    ``{'names': [...]}`` unless ``name`` is given: then the template of that name in full (an empty list when
    there is none).
    """
    tt = instance.text_templates()
    out: dict[str, Any] = {}
    if scope in ('personal', 'all'):
        out['personal'] = [template_row(t) for t in tt.personal() if name is None or t.name == name]
    if scope in ('predefined', 'all'):
        if name is None:
            out['predefined'] = {'names': tt.predefined_names()}
        else:
            found = tt.predefined(name)
            out['predefined'] = [template_row(found)] if found else []
    return out


def find_personal(tt: TextTemplates, template_id: int) -> TextTemplate:
    """One of the user's personal templates by id.

    :raises LookupError: if there is none.
    """
    for template in tt.personal():
        if template.id == template_id:
            return template
    raise LookupError(f'You have no personal text template {template_id}.')


def template_data(text: str | None = None, ops: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """The ``data`` of a template: a Quill delta from the ops, or one plain-text insert."""
    return {'ops': list(ops) if ops is not None else [{'insert': text or ''}]}


def change_members(group: Any, members: list[int], how: str) -> None:
    """Remove (``'remove'``), promote (``'promote'``) or demote (``'demote'``) each member, one request each.

    :raises RuntimeError: when one fails, naming the members already changed (those stay changed) and the
        error of the one that failed.
    """
    calls = {'remove': group.remove_user_by_id, 'promote': group.promote_admin, 'demote': group.demote_admin}
    done: list[int] = []
    for member in members:
        try:
            calls[how](member)
        except Exception as e:
            raise RuntimeError(f'Changing member {member} failed ({e}); already changed ({how}): '
                               f'{done or "none"}.') from e
        done.append(member)
