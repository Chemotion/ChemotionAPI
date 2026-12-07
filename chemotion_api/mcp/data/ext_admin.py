"""Plain-data helpers for the administration tools (M8.1): users, groups, devices and text templates."""
from __future__ import annotations

from typing import Any

from chemotion_api import Instance
from chemotion_api.mcp.data.common import plain
from chemotion_api.text_templates import TextTemplate, TextTemplates
from chemotion_api.user import Admin, Group, User

#: Keys of a device record that hold secrets; they are reported as ``True``/``False`` (set or not).
_SECRET_KEYS = ('novnc_password', 'novnc_token')
#: Keys of a user record the tools report.
_USER_KEYS = ('id', 'first_name', 'last_name', 'name_abbreviation', 'initials', 'name', 'email', 'type',
              'account_active', 'allocated_space', 'locked_at', 'confirmed_at', 'current_sign_in_at')


def admin_user(instance: Instance) -> Admin:
    """The logged-in administrator (``instance.get_user()``).

    :raises PermissionError: if the login is not an administrator's.
    """
    user = instance.get_user()
    if not isinstance(user, Admin):
        raise PermissionError('This needs an administrator login; you are logged in as '
                              f'{getattr(user, "user_type", None) or "a non-administrator"}.')
    return user


def user_row(user: User) -> dict[str, Any]:
    """``{'id', 'name', 'first_name', 'last_name', 'name_abbreviation', 'email', 'type'}`` of a loaded account
    (as :meth:`Admin.create_person` returns it)."""
    return {'id': user.id, 'name': user.name, 'first_name': user.first_name, 'last_name': user.last_name,
            'name_abbreviation': user.name_abbreviation, 'email': user.email, 'type': user.user_type}


def user_record(record: Any) -> dict[str, Any]:
    """The account fields of a server answer (a user as ``update_user`` returns it), without anything else."""
    if not isinstance(record, dict):
        return {}
    return {k: plain(record[k]) for k in _USER_KEYS if k in record}


def group_row(group: Group) -> dict[str, Any]:
    """``{'id', 'name', 'name_abbreviation', 'email', 'type', 'users', 'admins'}`` of a group; users and admins
    are ``{'id', 'name', 'initials', 'type'}``."""
    return {'id': group.id, 'name': group.name, 'name_abbreviation': group.name_abbreviation, 'email': group.email,
            'type': group.user_type, 'users': plain(group.users), 'admins': plain(group.admins)}


def groups(admin: Admin, name: str | None = None) -> list[dict[str, Any]]:
    """All groups of the ELN as :func:`group_row` rows, newest data as the server lists them; ``name`` keeps those
    whose name or abbreviation contains it (case ignored)."""
    rows = [group_row(g) for g in admin.fetchGroups()]
    if name:
        needle = name.lower()
        rows = [r for r in rows if needle in str(r['name']).lower() or needle in str(r['name_abbreviation']).lower()]
    return rows


def find_group(admin: Admin, group_id: int) -> Group:
    """The group ``group_id`` as the administrator's listing shows it.

    :raises LookupError: if there is none.
    """
    for group in admin.fetchGroups():
        if group.id == group_id:
            return group
    raise LookupError(f'There is no group with id {group_id}.')


def group_after(admin: Admin, group_id: int) -> dict[str, Any]:
    """:func:`group_row` of the group as it is now."""
    return group_row(find_group(admin, group_id))


def device_row(device: dict[str, Any]) -> dict[str, Any]:
    """A device record as plain data; the VNC password and token are reduced to whether they are set."""
    row = plain(device)
    for key in _SECRET_KEYS:
        if key in row:
            row[key] = bool(row[key])
    return row


def devices(admin: Admin, name: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
    """Devices (all, or those whose name matches) as :func:`device_row` rows."""
    return [device_row(d) for d in admin.list_devices(name, limit)]


def add_members(instance: Instance, admin: Admin, group_id: int, user_ids: list[int]) -> dict[str, Any]:
    """Add people to a group through the device manager; the group as it is afterwards."""
    instance.device_manager.add_users_to_group_by_id(find_group(admin, group_id), *user_ids)
    return group_after(admin, group_id)


def remove_members(admin: Admin, group_id: int, user_ids: list[int]) -> dict[str, Any]:
    """Take people out of a group; the group as it is afterwards."""
    admin.remove_users_from_group(find_group(admin, group_id), *user_ids)
    return group_after(admin, group_id)


def delete_group(admin: Admin, group_id: int, name_abbreviation: str) -> dict[str, Any]:
    """Delete a group; its abbreviation must be ``name_abbreviation`` (the client's guard).

    :raises ValueError: if the abbreviation does not match.
    """
    admin.delete_group(find_group(admin, group_id), confirm=name_abbreviation)
    return {'action': 'delete', 'id': group_id}


def set_group_admin(admin: Admin, group_id: int, user_id: int, is_admin: bool) -> dict[str, Any]:
    """Make a member an administrator of the group, or not; the group as it is afterwards."""
    admin.set_group_admin(find_group(admin, group_id), user_id, is_admin)
    return group_after(admin, group_id)


def detach_devices(admin: Admin, group_id: int, device_ids: list[int]) -> dict[str, Any]:
    """Detach devices from a group; the group as it is afterwards."""
    admin.remove_devices_from(find_group(admin, group_id), *device_ids)
    return group_after(admin, group_id)


def reset_password(admin: Admin, user_id: int, password: str | None = None) -> dict[str, Any]:
    """Set a user's password (random when ``password`` is None): ``{'id', 'password'}`` with the new one."""
    return {'id': user_id, 'password': admin.reset_password(user_id, password)}


def predefined_template(tt: TextTemplates, name: str) -> TextTemplate:
    """The predefined text template ``name``.

    :raises LookupError: if there is none.
    """
    found = tt.predefined(name)
    if found is None:
        raise LookupError(f'There is no predefined text template named {name!r}.')
    return found


def matrix(admin: Admin, matrix_id: int) -> dict[str, Any]:
    """The feature switch ``matrix_id`` as the listing shows it.

    :raises LookupError: if there is none.
    """
    for row in admin.matrices():
        if row.get('id') == matrix_id:
            return plain(row)
    raise LookupError(f'There is no feature switch {matrix_id}.')


def jobs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Background jobs without the serialized ``handler`` (it can hold the job's arguments)."""
    return [{k: plain(v) for k, v in row.items() if k != 'handler'} for row in rows]
