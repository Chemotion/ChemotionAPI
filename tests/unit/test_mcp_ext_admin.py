"""Offline tests of the administration tools (M8.1): schemas, rendering, effect classes, confirm and helpers."""
import ast
from types import SimpleNamespace

import pytest

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments, UnknownTool
from chemotion_api.mcp.data import ext_admin as data
from chemotion_api.mcp.tools.ext_admin import TOOLS
from chemotion_api.user import Admin, Person

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '
NAMES = ['admin_users', 'admin_user_access', 'admin_groups', 'admin_devices', 'admin_system', 'admin_support_links',
         'admin_ontologies', 'edit_predefined_text_templates']

# (tool, arguments, effect class of the rendered snippet)
CASES = [
    ('admin_users', {'action': 'find', 'name': 'ann'}, 'read'),
    ('admin_users', {'action': 'find', 'name': 'ann', 'types': ['Person', 'Admin'], 'limit': 20}, 'read'),
    ('admin_users', {'action': 'create', 'first_name': 'A', 'last_name': 'B', 'name_abbreviation': 'AB',
                     'password': 'abcdefgh1', 'email': 'a@b.org'}, 'write'),
    ('admin_users', {'action': 'update', 'id': 3, 'fields': {'first_name': 'X', 'allocated_space': 5}}, 'write'),
    ('admin_users', {'action': 'lock', 'id': 3}, 'write'),
    ('admin_users', {'action': 'unlock', 'id': 3}, 'write'),
    ('admin_users', {'action': 'restore', 'name_abbreviation': 'AB'}, 'write'),
    ('admin_users', {'action': 'restore', 'name_abbreviation': 'AB', 'user_id': 4}, 'write'),
    ('admin_users', {'action': 'default_space'}, 'read'),
    ('admin_users', {'action': 'set_default_space', 'megabytes': 100}, 'write'),
    ('admin_users', {'action': 'delete', 'id': 3, 'name_abbreviation': 'AB', 'confirm': True}, 'destructive'),
    ('admin_user_access', {'action': 'set_rights', 'user_id': 3, 'molecule_editor': True,
                           'generic_datasets_admin': False}, 'write'),
    ('admin_user_access', {'action': 'two_factor_link', 'user_id': 3}, 'write'),
    ('admin_user_access', {'action': 'reset_password', 'user_id': 3, 'confirm': True}, 'destructive'),
    ('admin_user_access', {'action': 'reset_password', 'user_id': 3, 'password': 'abcdefgh1', 'confirm': True},
     'destructive'),
    ('admin_user_access', {'action': 'disable_two_factor', 'user_id': 3, 'confirm': True}, 'destructive'),
    ('admin_groups', {'action': 'list'}, 'read'),
    ('admin_groups', {'action': 'list', 'name': 'lab'}, 'read'),
    ('admin_groups', {'action': 'create', 'first_name': 'A', 'last_name': 'B', 'name_abbreviation': 'AB'}, 'write'),
    ('admin_groups', {'action': 'add_members', 'group_id': 2, 'user_ids': [3, 4]}, 'write'),
    ('admin_groups', {'action': 'remove_members', 'group_id': 2, 'user_ids': [3]}, 'write'),
    ('admin_groups', {'action': 'set_admin', 'group_id': 2, 'user_id': 3, 'admin': True}, 'write'),
    ('admin_groups', {'action': 'remove_devices', 'group_id': 2, 'device_ids': [9]}, 'write'),
    ('admin_groups', {'action': 'delete', 'group_id': 2, 'name_abbreviation': 'AB', 'confirm': True}, 'destructive'),
    ('admin_devices', {'action': 'list'}, 'read'),
    ('admin_devices', {'action': 'list', 'name': 'nmr', 'limit': 10}, 'read'),
    ('admin_devices', {'action': 'get', 'device_id': 5}, 'read'),
    ('admin_devices', {'action': 'create', 'name': 'NMR', 'name_abbreviation': 'NM', 'email': 'n@x.org',
                       'serial_number': 'S1'}, 'write'),
    ('admin_devices', {'action': 'update', 'device_id': 5, 'fields': {'people': [1], 'datacollector_host': 'h'}},
     'write'),
    ('admin_devices', {'action': 'remove_user', 'device_id': 5, 'user_id': 3}, 'write'),
    ('admin_devices', {'action': 'test_sftp', 'device_id': 5, 'host': 'h', 'user': 'u', 'authentication': 'keyfile',
                       'key_name': 'k'}, 'read'),
    ('admin_devices', {'action': 'local_collectors'}, 'read'),
    ('admin_devices', {'action': 'get_metadata', 'device_id': 5}, 'read'),
    ('admin_devices', {'action': 'save_metadata', 'device_id': 5, 'metadata': {'name': 'x', 'publication_year': 2026}},
     'write'),
    ('admin_devices', {'action': 'sync_metadata', 'device_id': 5}, 'write'),
    ('admin_devices', {'action': 'delete', 'device_id': 5, 'name_abbreviation': 'NM', 'confirm': True}, 'destructive'),
    ('admin_system', {'action': 'disk_usage'}, 'read'),
    ('admin_system', {'action': 'jobs'}, 'read'),
    ('admin_system', {'action': 'matrices'}, 'read'),
    ('admin_system', {'action': 'spectra_layouts'}, 'read'),
    ('admin_system', {'action': 'restart_job', 'job_id': 7}, 'write'),
    ('admin_system', {'action': 'queue_task', 'task': 'rerender_reactions'}, 'write'),
    ('admin_system', {'action': 'update_matrix', 'matrix_id': 2, 'fields': {'label': 'L', 'include_ids': [1]}},
     'write'),
    ('admin_system', {'action': 'save_data_types', 'data_types': {'ir': 'IR'}, 'confirm': True}, 'destructive'),
    ('admin_support_links', {'action': 'list'}, 'read'),
    ('admin_support_links', {'action': 'add', 'label': 'Help', 'url': 'https://x.org', 'position': 2}, 'write'),
    ('admin_support_links', {'action': 'update', 'link_id': 1, 'fields': {'enabled': False}}, 'write'),
    ('admin_support_links', {'action': 'delete', 'link_id': 1, 'confirm': True}, 'destructive'),
    ('admin_ontologies', {'action': 'import_terms', 'owl_file': '/tmp/chmo.owl', 'confirm': True}, 'destructive'),
    ('admin_ontologies', {'action': 'set_terms', 'owl_name': 'chmo', 'enable': ['CHMO:1'], 'disable': ['CHMO:2']},
     'write'),
    ('edit_predefined_text_templates', {'action': 'create', 'name': 'n', 'text': 't'}, 'write'),
    ('edit_predefined_text_templates', {'action': 'create', 'name': 'n', 'ops': [{'insert': 't'}]}, 'write'),
    ('edit_predefined_text_templates', {'action': 'change', 'name': 'n', 'new_name': 'm'}, 'write'),
    ('edit_predefined_text_templates', {'action': 'change', 'name': 'n', 'text': 'x'}, 'write'),
    ('edit_predefined_text_templates', {'action': 'delete', 'name': 'n', 'confirm': True}, 'destructive'),
    ('edit_predefined_text_templates', {'action': 'toolbar', 'element_type': 'sample'}, 'read'),
    ('edit_predefined_text_templates', {'action': 'set_toolbar', 'element_type': 'sample',
                                        'groups': {'_toolbar': ['esi'], 'MS': ['hr']}}, 'write'),
]

INVALID = [
    ('admin_users', {}), ('admin_users', {'action': 'purge'}), ('admin_users', {'action': 'find'}),
    ('admin_users', {'action': 'find', 'name': ''}), ('admin_users', {'action': 'find', 'name': 'a', 'types': ['X']}),
    ('admin_users', {'action': 'find', 'name': 'a', 'limit': 51}),
    ('admin_users', {'action': 'find', 'name': 'a', 'id': 1}),
    ('admin_users', {'action': 'create', 'first_name': 'A', 'last_name': 'B', 'name_abbreviation': 'AB',
                     'password': 'short', 'email': 'a@b.org'}),
    ('admin_users', {'action': 'create', 'first_name': 'A'}),
    ('admin_users', {'action': 'update', 'id': 3}), ('admin_users', {'action': 'update', 'id': 3, 'fields': {}}),
    ('admin_users', {'action': 'update', 'id': 3, 'fields': {'password': 'x'}}),
    ('admin_users', {'action': 'update', 'id': 0, 'fields': {'enable': False}}),
    ('admin_users', {'action': 'update', 'id': 3, 'fields': {'type': 'Group'}}),
    ('admin_users', {'action': 'lock'}), ('admin_users', {'action': 'restore'}),
    ('admin_users', {'action': 'set_default_space', 'megabytes': -1}),
    # delete needs the check abbreviation and confirm true
    ('admin_users', {'action': 'delete', 'id': 3, 'name_abbreviation': 'AB'}),
    ('admin_users', {'action': 'delete', 'id': 3, 'name_abbreviation': 'AB', 'confirm': False}),
    ('admin_users', {'action': 'delete', 'id': 3, 'confirm': True}),
    ('admin_users', {'action': 'delete', 'id': 3, 'name_abbreviation': 'AB', 'confirm': 'yes'}),
    ('admin_users', {'action': 'lock', 'id': 3, 'confirm': True}),
    ('admin_user_access', {'action': 'set_rights', 'user_id': 3}),
    ('admin_user_access', {'action': 'set_rights', 'user_id': 3, 'molecule_editor': 'yes'}),
    ('admin_user_access', {'action': 'reset_password', 'user_id': 3}),
    ('admin_user_access', {'action': 'reset_password', 'user_id': 3, 'confirm': True, 'password': 'x'}),
    ('admin_user_access', {'action': 'disable_two_factor', 'user_id': 3}),
    ('admin_user_access', {'action': 'two_factor_link'}),
    ('admin_groups', {'action': 'add_members', 'group_id': 2}),
    ('admin_groups', {'action': 'add_members', 'group_id': 2, 'user_ids': []}),
    ('admin_groups', {'action': 'add_members', 'group_id': 2, 'user_ids': [1, 1]}),
    ('admin_groups', {'action': 'set_admin', 'group_id': 2, 'user_id': 3}),
    ('admin_groups', {'action': 'delete', 'group_id': 2, 'name_abbreviation': 'AB'}),
    ('admin_groups', {'action': 'delete', 'group_id': 2, 'confirm': True}),
    ('admin_groups', {'action': 'create', 'first_name': 'A', 'last_name': 'B'}),
    ('admin_devices', {'action': 'get'}), ('admin_devices', {'action': 'create', 'name': 'x'}),
    ('admin_devices', {'action': 'update', 'device_id': 5, 'fields': {'id': 1}}),
    ('admin_devices', {'action': 'update', 'device_id': 5, 'fields': {'people': ['a']}}),
    ('admin_devices', {'action': 'test_sftp', 'device_id': 5, 'host': 'h'}),
    ('admin_devices', {'action': 'test_sftp', 'device_id': 5, 'host': 'h', 'user': 'u', 'authentication': 'x'}),
    ('admin_devices', {'action': 'delete', 'device_id': 5, 'name_abbreviation': 'NM'}),
    ('admin_devices', {'action': 'delete', 'device_id': 5, 'confirm': True}),
    ('admin_devices', {'action': 'save_metadata', 'device_id': 5, 'metadata': {}}),
    ('admin_devices', {'action': 'list', 'device_id': 5}),
    ('admin_system', {'action': 'restart_job'}), ('admin_system', {'action': 'queue_task', 'task': 'drop_all'}),
    ('admin_system', {'action': 'update_matrix', 'matrix_id': 2}),
    ('admin_system', {'action': 'update_matrix', 'matrix_id': 2, 'fields': {'name': 'x'}}),
    ('admin_system', {'action': 'save_data_types', 'data_types': {'ir': 'IR'}}),
    ('admin_system', {'action': 'save_data_types', 'data_types': {}, 'confirm': True}),
    ('admin_system', {'action': 'jobs', 'confirm': True}),
    ('admin_support_links', {'action': 'add', 'label': 'x'}),
    ('admin_support_links', {'action': 'update', 'link_id': 1, 'fields': {'id': 3}}),
    ('admin_support_links', {'action': 'delete', 'link_id': 1}),
    ('admin_ontologies', {'action': 'import_terms', 'owl_file': 'x.owl'}),
    ('admin_ontologies', {'action': 'set_terms', 'owl_name': 'chmo'}),
    ('admin_ontologies', {'action': 'set_terms', 'owl_name': 'other', 'enable': ['a']}),
    ('edit_predefined_text_templates', {'action': 'create', 'name': 'n'}),
    ('edit_predefined_text_templates', {'action': 'create', 'name': 'n', 'text': 't', 'ops': [{'insert': 't'}]}),
    ('edit_predefined_text_templates', {'action': 'change', 'name': 'n'}),
    ('edit_predefined_text_templates', {'action': 'delete', 'name': 'n'}),
    ('edit_predefined_text_templates', {'action': 'toolbar', 'element_type': 'a;b'}),
    ('edit_predefined_text_templates', {'action': 'set_toolbar', 'element_type': 'sample'}),
    ('edit_predefined_text_templates', {'action': 'set_toolbar', 'element_type': 'sample', 'groups': {'a': 'esi'}}),
]

HOSTILE_ARGS = [
    ('admin_users', {'action': 'find', 'name': HOSTILE}),
    ('admin_users', {'action': 'create', 'first_name': HOSTILE, 'last_name': HOSTILE, 'name_abbreviation': 'AB',
                     'password': HOSTILE, 'email': HOSTILE}),
    ('admin_users', {'action': 'update', 'id': 3, 'fields': {'first_name': HOSTILE}}),
    ('admin_users', {'action': 'delete', 'id': 3, 'name_abbreviation': HOSTILE, 'confirm': True}),
    ('admin_groups', {'action': 'delete', 'group_id': 3, 'name_abbreviation': HOSTILE, 'confirm': True}),
    ('admin_groups', {'action': 'list', 'name': HOSTILE}),
    ('admin_devices', {'action': 'delete', 'device_id': 3, 'name_abbreviation': HOSTILE, 'confirm': True}),
    ('admin_devices', {'action': 'test_sftp', 'device_id': 3, 'host': HOSTILE, 'user': HOSTILE}),
    ('admin_devices', {'action': 'update', 'device_id': 3, 'fields': {'datacollector_dir': HOSTILE}}),
    ('admin_support_links', {'action': 'add', 'label': HOSTILE, 'url': HOSTILE}),
    ('admin_ontologies', {'action': 'import_terms', 'owl_file': HOSTILE, 'confirm': True}),
    ('admin_ontologies', {'action': 'set_terms', 'owl_name': 'chmo', 'enable': [HOSTILE]}),
    ('edit_predefined_text_templates', {'action': 'delete', 'name': HOSTILE, 'confirm': True}),
    ('edit_predefined_text_templates', {'action': 'create', 'name': HOSTILE, 'text': HOSTILE}),
    ('edit_predefined_text_templates', {'action': 'set_toolbar', 'element_type': 'sample',
                                        'groups': {HOSTILE: [HOSTILE]}}),
]


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


def test_module_exports_the_m8_1_tools():
    assert [t.name for t in TOOLS] == NAMES
    assert {t.work_package for t in TOOLS} == {'M8.1'}
    assert all(t.extended for t in TOOLS)
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)
    assert all(t.description.strip().endswith('.') and t.input_schema['additionalProperties'] is False for t in TOOLS)
    assert {t.name: t.effect for t in TOOLS} == {name: 'destructive' for name in NAMES}


def test_tools_are_offered_only_with_extended_tools():
    catalog.set_extended(False)
    assert not set(NAMES) & set(catalog.active())
    with pytest.raises(UnknownTool):
        catalog.call('admin_users', {'action': 'default_space'})
    catalog.set_extended(True)
    assert set(NAMES) <= set(catalog.active())


def test_admin_tools_say_they_need_an_administrator_login():
    for tool in TOOLS:
        if tool.name != 'edit_predefined_text_templates':
            assert 'Needs an administrator login' in tool.description, tool.name
    assert 'global text template editor' in TOOLS[-1].description


def test_every_action_has_a_case_and_every_destructive_action_needs_confirm():
    for tool in TOOLS:
        actions = set(tool.input_schema['properties']['action']['enum'])
        assert {a['action'] for n, a, _ in CASES if n == tool.name} == actions, tool.name


@pytest.mark.parametrize('name, args, effect', CASES)
def test_valid_arguments_render_conformant_source(name, args, effect):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    lines = source.splitlines()
    assert lines[0].endswith(f' {name} ({effect})')
    assert lines[1].startswith('# Effect:') == (effect == 'destructive')
    assert ('confirm' in args) == (effect == 'destructive')
    if effect == 'destructive':  # the destructive action's own confirm is the schema's, not a call argument
        assert 'confirm=True' not in source


@pytest.mark.parametrize('name, args, effect', [c for c in CASES if c[2] == 'destructive'])
def test_destructive_actions_fail_without_confirm(name, args, effect):
    without = {k: v for k, v in args.items() if k != 'confirm'}
    with pytest.raises(InvalidArguments, match='confirm'):
        catalog.call(name, without)
    with pytest.raises(InvalidArguments, match='confirm'):
        catalog.call(name, {**args, 'confirm': False})


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile_strings_stay_inside_literals(name, args):
    try:
        source = catalog.call(name, args)
    except InvalidArguments:  # a pattern or length limit may refuse the string outright: also safe
        return
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert not any(isinstance(n, ast.Import) for n in tree.body)
    assert [n for n in tree.body if isinstance(n, ast.Expr) and not isinstance(n.value, ast.Call)] == []
    assert 'os' not in {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert len([ln for ln in source.splitlines() if ln.startswith('# Effect:')]) <= 1


def test_snippets_read_as_described():
    assert catalog.call('admin_users', {'action': 'lock', 'id': 3}).splitlines()[1:] == [
        'from chemotion_api.mcp.data import ext_admin',
        'admin = ext_admin.admin_user(instance)',
        "record = admin.update_user(3, **{'enable': False})",
        'result = ext_admin.user_record(record)']
    assert catalog.call('admin_groups', {'action': 'delete', 'group_id': 2, 'name_abbreviation': 'AB',
                                         'confirm': True}).splitlines()[1:] == [
        '# Effect: deletes group 2 (AB) with its memberships; the web UI cannot bring it back.',
        'from chemotion_api.mcp.data import ext_admin',
        'admin = ext_admin.admin_user(instance)',
        "result = ext_admin.delete_group(admin, 2, 'AB')"]
    assert catalog.call('admin_devices', {'action': 'delete', 'device_id': 5, 'name_abbreviation': 'NM',
                                          'confirm': True}).splitlines()[4:] == [
        "admin.delete_device(5, confirm='NM')", "result = {'action': 'delete', 'device_id': 5}"]
    assert catalog.call('admin_users', {'action': 'set_default_space', 'megabytes': 7}).splitlines()[3] == \
        'admin.set_default_allocated_space(7)'


# --- helpers ------------------------------------------------------------------------------------------------------

def test_admin_user_refuses_a_non_administrator():
    person = Person(None)  # type: ignore[arg-type]
    person.user_type = 'Person'
    with pytest.raises(PermissionError, match='administrator login'):
        data.admin_user(SimpleNamespace(get_user=lambda: person))
    admin = Admin(None)  # type: ignore[arg-type]
    assert data.admin_user(SimpleNamespace(get_user=lambda: admin)) is admin


def test_device_row_hides_the_vnc_secrets():
    row = data.device_row({'id': 1, 'name': 'd', 'novnc_password': 'secret', 'novnc_token': '', 'novnc_target': 'h'})
    assert row == {'id': 1, 'name': 'd', 'novnc_password': True, 'novnc_token': False, 'novnc_target': 'h'}


def test_user_record_keeps_account_fields_only():
    record = {'id': 1, 'email': 'a@b.org', 'first_name': 'A', 'encrypted_password': 'x', 'type': 'Person'}
    assert data.user_record(record) == {'id': 1, 'email': 'a@b.org', 'first_name': 'A', 'type': 'Person'}
    assert data.user_record(None) == {}


def test_jobs_drop_the_handler():
    assert data.jobs([{'id': 1, 'queue': 'q', 'handler': '--- !ruby secret', 'attempts': 0}]) == [
        {'id': 1, 'queue': 'q', 'attempts': 0}]


def _group(group_id, abbreviation):
    group = SimpleNamespace(id=group_id, name='G', name_abbreviation=abbreviation, email='e', user_type='Group',
                            users=[{'id': 3}], admins=[])
    return group


class FakeAdmin:
    def __init__(self):
        self.calls = []
        self.group = _group(2, 'GR')

    def fetchGroups(self):
        return [self.group]

    def delete_group(self, group, confirm):
        self.calls.append(('delete_group', group.id, confirm))

    def remove_users_from_group(self, group, *users):
        self.calls.append(('remove', group.id, users))

    def set_group_admin(self, group, user, admin):
        self.calls.append(('set_admin', group.id, user, admin))

    def remove_devices_from(self, group, *devices):
        self.calls.append(('detach', group.id, devices))

    def reset_password(self, user, password=None):
        self.calls.append(('reset', user, password))
        return password or 'random-pw'


def test_group_helpers_find_the_group_and_pass_the_check_abbreviation():
    admin = FakeAdmin()
    assert data.groups(admin)[0]['name_abbreviation'] == 'GR'
    assert data.groups(admin, 'zzz') == [] and len(data.groups(admin, 'gr')) == 1
    with pytest.raises(LookupError):
        data.find_group(admin, 99)
    assert data.delete_group(admin, 2, 'GR') == {'action': 'delete', 'id': 2}
    assert admin.calls == [('delete_group', 2, 'GR')]
    assert data.remove_members(admin, 2, [3])['id'] == 2
    assert data.set_group_admin(admin, 2, 3, True)['id'] == 2
    assert data.detach_devices(admin, 2, [9])['id'] == 2
    assert admin.calls[1:] == [('remove', 2, (3,)), ('set_admin', 2, 3, True), ('detach', 2, (9,))]


def test_add_members_goes_through_the_device_manager():
    admin = FakeAdmin()
    seen = []
    manager = SimpleNamespace(add_users_to_group_by_id=lambda group, *ids: seen.append((group.id, ids)))
    row = data.add_members(SimpleNamespace(device_manager=manager), admin, 2, [3, 4])
    assert seen == [(2, (3, 4))] and row['id'] == 2


def test_reset_password_returns_the_new_password():
    admin = FakeAdmin()
    assert data.reset_password(admin, 5) == {'id': 5, 'password': 'random-pw'}
    assert data.reset_password(admin, 5, 'abcdefgh') == {'id': 5, 'password': 'abcdefgh'}


def test_predefined_template_must_exist():
    tt = SimpleNamespace(predefined=lambda name: None)
    with pytest.raises(LookupError, match='nope'):
        data.predefined_template(tt, 'nope')  # type: ignore[arg-type]


def test_user_row_has_the_email_and_split_name():
    """create_person now returns the loaded account, so the result carries its email and split name."""
    user = SimpleNamespace(id=4, name='Temp User', first_name='Temp', last_name='User', name_abbreviation='TU',
                           email='t@u.example', user_type='Person')
    assert data.user_row(user) == {'id': 4, 'name': 'Temp User', 'first_name': 'Temp', 'last_name': 'User',
                                   'name_abbreviation': 'TU', 'email': 't@u.example', 'type': 'Person'}
