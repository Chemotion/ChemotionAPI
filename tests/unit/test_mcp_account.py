"""Offline tests of the account tools (M5.2): schemas, rendering, helpers and the client additions (G19
affiliations, G20 notifications, group members)."""
import ast
import json
from types import SimpleNamespace

import pytest

from chemotion_api import Instance, notifications
from chemotion_api.connection import ChemotionServerError
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.mcp.data import account as data
from chemotion_api.mcp.tools.account import TOOLS
from chemotion_api.profile import Profile
from chemotion_api.text_templates import TextTemplate
from chemotion_api.user import Affiliation, Group, Person

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '
SHORT = '");os.system(0)#\'\n'  # fits the 20-character fields
NAMES = ['get_account', 'update_account_settings', 'edit_affiliations', 'edit_group', 'list_notifications',
         'update_notifications', 'list_text_templates', 'edit_text_template']

ALL_VALID = [
    ('get_account', {}),
    ('get_account', {'parts': ['profile', 'affiliations', 'groups', 'labels', 'security', 'ketcher', 'inventory']}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'show_sample_name', 'value': True}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'curation', 'value': 1}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'inbox_auto', 'value': False}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'default_structure_editor', 'value': 'ketcher'}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'layout_detail_sample', 'value': {'a': 1}}),
    ('update_account_settings', {'setting': 'ketcher_options', 'value': {'showAtomIds': True}}),
    ('update_account_settings', {'setting': 'short_label_counter', 'key': 'samples', 'value': 5}),
    ('update_account_settings', {'setting': 'reaction_short_label', 'prefix': 'R', 'count': 3}),
    ('update_account_settings', {'setting': 'inventory_label', 'prefix': 'P', 'name': 'Lab', 'counter': 1,
                                'collection_ids': [3, 4]}),
    ('edit_affiliations', {'action': 'add', 'organization': 'KIT', 'country': 'Germany', 'from': '2020-01'}),
    ('edit_affiliations', {'action': 'change', 'id': 2, 'department': None, 'to': '2025-12'}),
    ('edit_affiliations', {'action': 'change', 'id': 2, 'organization': 'KIT'}),
    ('edit_affiliations', {'action': 'delete', 'id': 2, 'confirm': True}),
    ('edit_group', {'action': 'create', 'first_name': 'Lab', 'last_name': 'Team', 'name_abbreviation': 'LT',
                    'email': 'a@b.de', 'user_ids': [2], 'user_names': ['Max Mustermann']}),
    ('edit_group', {'action': 'add_members', 'group_id': 4, 'user_ids': [2, 3]}),
    ('edit_group', {'action': 'remove_members', 'group_id': 4, 'user_names': ['MM']}),
    ('edit_group', {'action': 'set_admin', 'group_id': 4, 'admin': True, 'user_ids': [2]}),
    ('edit_group', {'action': 'set_admin', 'group_id': 4, 'admin': False, 'user_ids': [2]}),
    ('edit_group', {'action': 'delete', 'group_id': 4, 'confirm': True}),
    ('list_notifications', {}),
    ('list_notifications', {'status': 'archived', 'limit': 5, 'with_channels': False}),
    ('update_notifications', {'action': 'ack', 'ids': [1, 2]}),
    ('update_notifications', {'action': 'archive', 'ids': [1]}),
    ('update_notifications', {'action': 'subscribe', 'channel_id': 4}),
    ('update_notifications', {'action': 'unsubscribe', 'channel_id': 4}),
    ('list_text_templates', {}),
    ('list_text_templates', {'scope': 'predefined', 'name': 'esi'}),
    ('edit_text_template', {'action': 'add', 'name': 'n', 'text': 'body'}),
    ('edit_text_template', {'action': 'add', 'name': 'n', 'ops': [{'insert': 'x\n'}]}),
    ('edit_text_template', {'action': 'change', 'id': 3, 'name': 'new'}),
    ('edit_text_template', {'action': 'change', 'id': 3, 'text': 'new'}),
    ('edit_text_template', {'action': 'delete', 'id': 3, 'confirm': True}),
]

INVALID = [
    ('get_account', {'parts': ['password']}),
    ('get_account', {'parts': ['profile', 'profile']}),
    ('get_account', {'extra': 1}),
    ('update_account_settings', {}),
    ('update_account_settings', {'setting': 'password', 'value': 'x'}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'show_sample_name'}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'show_sample_name', 'value': 1}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'curation', 'value': True}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'curation', 'value': 3}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'other', 'value': True}),
    ('update_account_settings', {'setting': 'display_flag', 'key': 'curation', 'value': 2, 'prefix': 'x'}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'chmo', 'value': {}}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'inbox_auto', 'value': 'yes'}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'layout', 'value': 'x'}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'default_structure_editor', 'value': {}}),
    ('update_account_settings', {'setting': 'ketcher_options', 'value': 'x'}),
    ('update_account_settings', {'setting': 'ketcher_options'}),
    ('update_account_settings', {'setting': 'short_label_counter', 'key': 'samples', 'value': -1}),
    ('update_account_settings', {'setting': 'short_label_counter', 'key': 'a b', 'value': 1}),
    ('update_account_settings', {'setting': 'short_label_counter', 'key': 'samples', 'value': 1.5}),
    ('update_account_settings', {'setting': 'reaction_short_label', 'prefix': 'R'}),
    ('update_account_settings', {'setting': 'reaction_short_label', 'prefix': 'R', 'count': -1}),
    ('update_account_settings', {'setting': 'inventory_label', 'prefix': 'P', 'name': 'L', 'counter': 1,
                                 'collection_ids': []}),
    ('update_account_settings', {'setting': 'inventory_label', 'prefix': 'P', 'name': 'L', 'counter': 1}),
    ('edit_affiliations', {}),
    ('edit_affiliations', {'action': 'add'}),
    ('edit_affiliations', {'action': 'add', 'organization': 'KIT', 'from': '2020-13'}),
    ('edit_affiliations', {'action': 'add', 'organization': 'KIT', 'from': '2020'}),
    ('edit_affiliations', {'action': 'add', 'organization': 'KIT', 'id': 2}),
    ('edit_affiliations', {'action': 'add', 'organization': 'KIT', 'department': None}),
    ('edit_affiliations', {'action': 'change', 'id': 2}),
    ('edit_affiliations', {'action': 'change', 'organization': 'KIT'}),
    ('edit_affiliations', {'action': 'change', 'id': 2, 'from': None}),
    ('edit_affiliations', {'action': 'delete', 'id': 2}),
    ('edit_affiliations', {'action': 'delete', 'id': 2, 'confirm': False}),
    ('edit_affiliations', {'action': 'delete', 'confirm': True}),
    ('edit_affiliations', {'action': 'delete', 'id': 2, 'confirm': True, 'organization': 'x'}),
    ('edit_group', {'action': 'create', 'first_name': 'a', 'last_name': 'b'}),
    ('edit_group', {'action': 'create', 'first_name': 'a', 'last_name': 'b', 'name_abbreviation': 'ab', 'group_id': 1}),
    ('edit_group', {'action': 'create', 'first_name': 'a', 'last_name': 'b', 'name_abbreviation': 'x'}),
    ('edit_group', {'action': 'create', 'first_name': 'a', 'last_name': 'b', 'name_abbreviation': 'toolong'}),
    ('edit_group', {'action': 'add_members', 'group_id': 4}),
    ('edit_group', {'action': 'add_members', 'user_ids': [2]}),
    ('edit_group', {'action': 'add_members', 'group_id': 4, 'user_ids': []}),
    ('edit_group', {'action': 'add_members', 'group_id': 4, 'user_ids': [2, 2]}),
    ('edit_group', {'action': 'remove_members', 'group_id': 4, 'user_ids': list(range(1, 52))}),
    ('edit_group', {'action': 'set_admin', 'group_id': 4, 'user_ids': [2]}),
    ('edit_group', {'action': 'delete', 'group_id': 4}),
    ('edit_group', {'action': 'delete', 'group_id': 4, 'confirm': False}),
    ('edit_group', {'action': 'delete', 'group_id': 4, 'confirm': True, 'user_ids': [2]}),
    ('edit_group', {'action': 'merge', 'group_id': 4}),
    ('list_notifications', {'status': 'deleted'}),
    ('list_notifications', {'limit': 0}),
    ('list_notifications', {'limit': 501}),
    ('update_notifications', {'action': 'ack'}),
    ('update_notifications', {'action': 'ack', 'ids': []}),
    ('update_notifications', {'action': 'ack', 'ids': [1, 1]}),
    ('update_notifications', {'action': 'ack', 'ids': [0]}),
    ('update_notifications', {'action': 'ack', 'ids': [1], 'channel_id': 2}),
    ('update_notifications', {'action': 'subscribe', 'ids': [1]}),
    ('update_notifications', {'action': 'subscribe'}),
    ('update_notifications', {'action': 'delete', 'ids': [1]}),
    ('list_text_templates', {'scope': 'admin'}),
    ('list_text_templates', {'name': ''}),
    ('edit_text_template', {'action': 'add', 'name': 'n'}),
    ('edit_text_template', {'action': 'add', 'name': 'n', 'text': 'a', 'ops': [{'insert': 'a'}]}),
    ('edit_text_template', {'action': 'add', 'text': 'a'}),
    ('edit_text_template', {'action': 'add', 'name': 'n', 'ops': []}),
    ('edit_text_template', {'action': 'add', 'name': 'n', 'ops': ['x']}),
    ('edit_text_template', {'action': 'change', 'id': 3}),
    ('edit_text_template', {'action': 'change', 'id': 3, 'text': 'a', 'ops': [{'insert': 'a'}]}),
    ('edit_text_template', {'action': 'change', 'name': 'n'}),
    ('edit_text_template', {'action': 'delete', 'id': 3}),
    ('edit_text_template', {'action': 'delete', 'id': 3, 'confirm': False}),
    ('edit_text_template', {'action': 'delete', 'id': 3, 'confirm': True, 'name': 'x'}),
]

#: arguments that put a hostile string into every free-text argument of the tool
HOSTILE_ARGS = [
    ('update_account_settings', {'setting': 'ketcher_options', 'value': {HOSTILE: HOSTILE}}),
    ('update_account_settings', {'setting': 'profile_data', 'key': 'default_structure_editor', 'value': HOSTILE}),
    ('update_account_settings', {'setting': 'reaction_short_label', 'prefix': SHORT, 'count': 1}),
    ('update_account_settings', {'setting': 'inventory_label', 'prefix': SHORT, 'name': HOSTILE, 'counter': 1,
                                 'collection_ids': [1]}),
    ('edit_affiliations', {'action': 'add', 'organization': HOSTILE, 'department': HOSTILE, 'group': HOSTILE,
                           'country': HOSTILE}),
    ('edit_group', {'action': 'create', 'first_name': HOSTILE, 'last_name': HOSTILE, 'name_abbreviation': '"\n#\'',
                    'email': HOSTILE, 'user_names': [HOSTILE]}),
    ('list_text_templates', {'name': HOSTILE}),
    ('edit_text_template', {'action': 'add', 'name': HOSTILE, 'text': HOSTILE}),
    ('edit_text_template', {'action': 'add', 'name': HOSTILE, 'ops': [{'insert': HOSTILE}]}),
]


def test_module_exports_the_m5_2_tools():
    assert [t.name for t in TOOLS] == NAMES
    assert {t.work_package for t in TOOLS} == {'M5.2'}
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in TOOLS)


def test_effect_classes_follow_the_contract():
    assert {t.name: t.effect for t in TOOLS} == {
        'get_account': 'read', 'update_account_settings': 'write', 'edit_affiliations': 'destructive',
        'edit_group': 'destructive', 'list_notifications': 'read', 'update_notifications': 'write',
        'list_text_templates': 'read', 'edit_text_template': 'destructive'}
    for tool in TOOLS:
        assert tool.input_schema['additionalProperties'] is False
        assert tool.description.strip().endswith('.')


def test_every_tool_has_valid_arguments_in_this_file():
    assert {n for n, _ in ALL_VALID} == set(NAMES)
    assert {n for n, _ in INVALID} == set(NAMES)


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render_conformant_source(name, args):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    assert f' {name} (' in source.splitlines()[0]


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments_are_rejected(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile_strings_stay_inside_literals(name, args):
    source = catalog.call(name, args)
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    imports = [ast.unparse(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert all(i.startswith('from chemotion_api') for i in imports)
    assert 'system' not in catalog.call_targets(source)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {'os', 'system', 'boom'}
    assert any(isinstance(n, ast.Constant) and isinstance(n.value, str) and 'os.system' in n.value
               for n in ast.walk(tree))
    for line in source.splitlines():
        if line.startswith('#'):
            assert line.startswith(('# chemotion_api', '# Effect:'))


def test_destructive_actions_name_their_effect_and_others_do_not():
    for name, args in ALL_VALID:
        source = catalog.call(name, args)
        head = source.splitlines()
        deleting = args.get('action') == 'delete'
        assert (head[0].endswith('(destructive)')) == deleting, (name, args)
        assert (head[1].startswith('# Effect:') and str(args.get('id', args.get('group_id'))) in head[1]) == deleting


def test_confirm_is_required_exactly_for_deleting():
    for name in ('edit_affiliations', 'edit_group', 'edit_text_template'):
        deletes = [a for n, a in ALL_VALID if n == name and a['action'] == 'delete']
        assert len(deletes) == 1
        without = {k: v for k, v in deletes[0].items() if k != 'confirm'}
        with pytest.raises(InvalidArguments, match='confirm'):
            catalog.call(name, without)
        catalog.call(name, deletes[0])
        for other in (a for n, a in ALL_VALID if n == name and a['action'] != 'delete'):
            assert 'confirm' not in other
            catalog.call(name, other)


def test_snippets_read_as_described():
    assert catalog.call('update_account_settings',
                        {'setting': 'display_flag', 'key': 'show_sample_name', 'value': False}).splitlines()[2:] == [
        'profile = instance.profile()', 'profile.show_sample_name = False', 'profile.save()',
        "result = {'setting': 'display_flag', 'key': 'show_sample_name', 'value': profile.show_sample_name}"]
    assert catalog.call('edit_affiliations', {'action': 'change', 'id': 2, 'department': None,
                                              'from': '2020-01'}).splitlines()[2:] == [
        'person = instance.get_user()',
        "affiliation = person.update_affiliation(2, department=None, from_='2020-01')",
        'result = account.affiliation_row(affiliation)']
    src = catalog.call('edit_group', {'action': 'set_admin', 'group_id': 4, 'admin': False, 'user_ids': [2]})
    assert "account.change_members(group, members, 'demote')" in src and 'promote' not in src
    src = catalog.call('update_notifications', {'action': 'archive', 'ids': [3]})
    assert 'instance.acknowledge_notifications([3], archive=True)' in src
    src = catalog.call('update_notifications', {'action': 'unsubscribe', 'channel_id': 5})
    assert 'instance.set_channel_subscription(5, False)' in src
    src = catalog.call('edit_text_template', {'action': 'change', 'id': 3, 'name': 'x', 'text': 't'})
    assert "template.name = 'x'" in src and 'templates.update_personal(template)' in src


# ---- helpers

class _Res:
    def __init__(self, status, payload=None, text=''):
        self.status_code, self._payload, self.text = status, payload, text or json.dumps(payload)
        self.content = b'x'
        self.url, self.reason = 'http://eln.test', 'x'

    def json(self):
        return self._payload


class _Session:
    """Answers each request from a list of ``(method, path-prefix, response)`` or, simply, in order."""

    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def _next(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.responses.pop(0)

    def get(self, url, **kw): return self._next('get', url, **kw)
    def post(self, url, **kw): return self._next('post', url, **kw)
    def put(self, url, **kw): return self._next('put', url, **kw)
    def delete(self, url, **kw): return self._next('delete', url, **kw)


def _row(i, org='KIT', frm='2020-01-01', to=None, **extra):
    return {'id': i, 'organization': org, 'department': None, 'group': None, 'country': None, 'from': frm,
            'to': to, **extra}


def test_affiliation_and_group_rows():
    aff = Affiliation.from_json(_row(3, 'KIT', '2020-01-01', '2021-06-30', department='D', country='Germany'))
    assert data.affiliation_row(aff) == {'id': 3, 'organization': 'KIT', 'department': 'D', 'group': None,
                                         'country': 'Germany', 'from': '2020-01', 'to': '2021-06'}
    group = Group(SimpleNamespace()).populate({'id': 9, 'name': 'Lab Team', 'initials': 'LT',
                                               'users': [{'id': 1, 'name': 'A B', 'initials': 'AB', 'type': 'Person'}],
                                               'admins': []})
    assert data.group_row(group) == {'id': 9, 'name': 'Lab Team', 'name_abbreviation': 'LT',
                                     'users': [{'id': 1, 'name': 'A B', 'initials': 'AB', 'type': 'Person'}],
                                     'admins': []}


def test_group_keeps_members_and_admins_from_the_payload():
    # fails without Group.users / Group.admins: populate only copies attributes the object has
    group = Group(SimpleNamespace()).populate({'id': 1, 'name': 'G', 'initials': 'G', 'users': [{'id': 2}],
                                               'admins': [{'id': 2}]})
    assert group.users == [{'id': 2}] and group.admins == [{'id': 2}]


def test_find_group():
    person = SimpleNamespace(get_groups=lambda: [SimpleNamespace(id=1), SimpleNamespace(id=2)])
    assert data.find_group(person, 2).id == 2
    with pytest.raises(LookupError, match='group with id 9'):
        data.find_group(person, 9)


def _people(*people):
    return SimpleNamespace(find_user_by_name=lambda n: [p for p in people if n.lower() in p.name.lower()
                                                        or n.lower() == p.initials.lower()])


def _p(id_, name, initials):
    return SimpleNamespace(id=id_, name=name, initials=initials)


def test_resolve_users():
    inst = _people(_p(2, 'Max Mustermann', 'MM'), _p(3, 'Max Mueller', 'MMU'), _p(4, 'Anna', 'AN'))
    assert data.resolve_users(inst, ids=[7, 2], names=['max mustermann', 'Max Mueller', 'Anna']) == [7, 2, 3, 4]
    with pytest.raises(LookupError, match='does not name exactly one person'):
        data.resolve_users(inst, names=['MMU'])  # abbreviations are not searched by the ELN
    assert data.resolve_users(inst) == []
    with pytest.raises(LookupError, match=r"'Max' does not name exactly one person.*Max Mueller \(MMU, id 3\)"):
        data.resolve_users(inst, names=['Max'])
    with pytest.raises(LookupError, match='nobody'):
        data.resolve_users(inst, names=['Zed'])


def test_profile_row_shortens_ontology_lists_and_hides_server_paths():
    profile = Profile(data={'chmo': [{'a': 1}] * 300, 'layout': {'sample': 1}, 'inbox_auto': True},
                      show_sample_name=True, curation=2,
                      structure_templates=[{'name': 't', 'props': {'path': '/srv/x/1.txt', 'k': 1}}])
    row = data.profile_row(profile)
    assert row['data'] == {'chmo': {'entries': 300}, 'layout': {'sample': 1}, 'inbox_auto': True}
    assert row['structure_templates'] == [{'name': 't', 'props': {'k': 1}}]
    assert row['show_sample_name'] is True and row['curation'] == 2


def test_check_profile_saved_detects_silently_dropped_keys():
    profile = Profile(data={'inbox_auto': False, 'layout_detail_sample': {'a': 1, 'b': 2}})
    assert data.check_profile_saved(profile, 'inbox_auto', False) == {'setting': 'profile_data', 'key': 'inbox_auto',
                                                                      'value': False}
    assert data.check_profile_saved(profile, 'layout_detail_sample', {'a': 1})['value'] == {'a': 1, 'b': 2}
    with pytest.raises(ValueError, match='did not store'):
        data.check_profile_saved(profile, 'inbox_auto', True)
    with pytest.raises(ValueError, match='did not store'):
        data.check_profile_saved(profile, 'inbox_manual', True)


def test_set_counter_refuses_an_unknown_counter():
    counters = {'samples': '5'}
    sets = []
    inst = SimpleNamespace(get_user=lambda: SimpleNamespace(counters=counters),
                           set_short_label_counter=lambda k, v: sets.append((k, v)) or counters.update({k: str(v)}))
    assert data.set_counter(inst, 'samples', 9) == {'setting': 'short_label_counter', 'key': 'samples', 'was': '5',
                                                    'value': '9'}
    with pytest.raises(LookupError, match='No counter'):
        data.set_counter(inst, 'nope', 1)
    assert sets == [('samples', 9)]


def test_inventory_label_result_and_rows():
    inv = [{'inventory_id': 4, 'collections': [{'id': 3}]}, {'inventory_id': None, 'collections': [{'id': 8}]}]
    assert data.inventory_label_result(inv, [3, 8], 'P', 'Lab', 2) == {
        'setting': 'inventory_label', 'prefix': 'P', 'name': 'Lab', 'counter': 2,
        'collections': [{'id': 3, 'inventory_id': 4}, {'id': 8, 'inventory_id': None}]}
    inst = SimpleNamespace(inventory_collections=lambda: [
        {'inventory_id': 4, 'inventory': {'prefix': 'P'}, 'collections': [{'id': 3, 'label': 'A', 'x': 1}]},
        {'inventory_id': None, 'inventory': None, 'collections': [{'id': 8, 'label': 'B'}, {'id': 9, 'label': 'C'}]}])
    assert data.inventory_rows(inst) == {'inventories': [{'inventory_id': 4, 'inventory': {'prefix': 'P'},
                                                          'collections': [{'id': 3, 'label': 'A'}]}],
                                         'collections_without_inventory': 2}


def _account_instance():
    person = Person(SimpleNamespace())
    person.populate({'id': 7, 'email': 'a@b.de', 'first_name': 'A', 'last_name': 'B', 'initials': 'AB',
                     'counters': {'samples': '1'}, 'type': 'Person'})
    person.get_groups = lambda: [Group(SimpleNamespace()).populate({'id': 2, 'name': 'G', 'initials': 'G'})]
    return SimpleNamespace(
        get_user=lambda: person, profile=lambda: Profile(data={'chmo': [1]}, curation=2),
        get_affiliations=lambda: [Affiliation.from_json(_row(1))],
        get_user_labels=lambda: [SimpleNamespace(id=1, title='t', color='red', description=None, access_level=0)],
        two_factor_enabled=lambda: False,
        api_tokens=lambda: [SimpleNamespace(id=5, name='ci', expires_at='2027-01-01', revoked=False,
                                            token='chemtoken_secret')],
        ketcher_options=lambda: {'a': 1}, inventory_collections=lambda: [])


def test_get_account_returns_identity_and_requested_parts_without_secrets():
    inst = _account_instance()
    base = data.get_account(inst)
    assert base['id'] == 7 and base['counters'] == {'samples': '1'} and 'profile' not in base
    full = data.get_account(inst, list(data.PARTS))
    assert set(full) - set(base) == set(data.PARTS)
    assert full['security'] == {'two_factor_enabled': False, 'api_tokens': [
        {'id': 5, 'name': 'ci', 'expires_at': '2027-01-01', 'revoked': False}]}
    assert 'chemtoken_secret' not in json.dumps(full)
    assert full['profile']['data'] == {'chmo': {'entries': 1}}
    assert full['groups'][0]['id'] == 2 and full['affiliations'][0]['organization'] == 'KIT'
    json.dumps(full)


def test_notification_rows_and_listing():
    msgs = [{'id': 3, 'subject': 's', 'content': {'data': 'text'}, 'is_ack': 0, 'channel_type': 8,
             'sender_name': 'X', 'created_at': 't'}, {'id': 2, 'is_ack': 2, 'content': {}}, {'id': 1, 'is_ack': 1}]
    asked = []
    inst = SimpleNamespace(notifications=lambda s: asked.append(s) or msgs,
                           notification_channels=lambda: [{'id': 4, 'subject': 'c', 'msg_template': None,
                                                           'subscribed': None}])
    out = data.notifications(inst, 'archived', limit=2)
    assert asked == [2] and out['total'] == 3 and [n['id'] for n in out['notifications']] == [3, 2]
    assert out['notifications'][0] == {'id': 3, 'subject': 's', 'text': 'text', 'status': 'unread', 'is_ack': 0,
                                       'channel_type': 8, 'sender': 'X', 'created_at': 't',
                                       'content': {'data': 'text'}}
    assert out['notifications'][1]['status'] == 'archived'
    assert out['channels'][0]['subscribed'] is None
    assert 'channels' not in data.notifications(inst, 'all', with_channels=False) and asked[-1] == 9


def test_text_template_helpers():
    t = TextTemplate(3, 'n', 'x', {'ops': [{'insert': 'a'}, {'insert': 'b\n'}]})
    assert data.template_row(t) == {'id': 3, 'name': 'n', 'text': 'ab\n', 'ops': [{'insert': 'a'}, {'insert': 'b\n'}]}
    assert data.template_data(text='hi') == {'ops': [{'insert': 'hi'}]}
    assert data.template_data(ops=[{'insert': 'x'}]) == {'ops': [{'insert': 'x'}]}
    tt = SimpleNamespace(personal=lambda: [t], predefined_names=lambda: ['esi', 'h-nmr'],
                         predefined=lambda n: t if n == 'esi' else None)
    inst = SimpleNamespace(text_templates=lambda: tt)
    assert data.find_personal(tt, 3) is t
    with pytest.raises(LookupError):
        data.find_personal(tt, 4)
    assert data.text_templates(inst, 'all') == {'personal': [data.template_row(t)],
                                                'predefined': {'names': ['esi', 'h-nmr']}}
    assert data.text_templates(inst, 'predefined', 'esi')['predefined'] == [data.template_row(t)]
    assert data.text_templates(inst, 'predefined', 'nope')['predefined'] == []
    assert data.text_templates(inst, 'personal', 'other') == {'personal': []}


# ---- client additions G19: affiliations

def _person(session):
    return Person(session)


def test_add_affiliation_posts_the_fields_and_finds_the_new_row():
    session = _Session(_Res(200, [_row(1)]), _Res(201, None, '201'), _Res(200, [_row(1), _row(5, 'MIT', '2020-01-01')]))
    aff = _person(session).add_affiliation('MIT', country='USA', from_='2020-01', to='2021-12')
    assert aff.id == 5 and aff.organization == 'MIT'
    method, url, kw = session.calls[1]
    assert (method, url) == ('post', '/api/v1/affiliations')
    assert kw['data'] == {'organization': 'MIT', 'country': 'USA', 'from': '2020-01', 'to': '2021-12'}


@pytest.mark.parametrize('kwargs', [{'organization': ''}, {'organization': '  '},
                                    {'organization': 'X', 'from_': '2020'}, {'organization': 'X', 'to': '2020-13'},
                                    {'organization': 'X', 'from_': '2020-01-15x'}])
def test_add_affiliation_refuses_before_sending(kwargs):
    session = _Session()
    with pytest.raises(ValueError):
        _person(session).add_affiliation(**kwargs)
    assert session.calls == []


def test_add_affiliation_reports_a_row_that_does_not_appear():
    session = _Session(_Res(200, []), _Res(201, None, '201'), _Res(200, []))
    with pytest.raises(ConnectionError, match='did not list it'):
        _person(session).add_affiliation('X')


def test_update_affiliation_keeps_what_is_not_given_and_clears_none():
    current = _row(5, 'KIT', '2020-01-01', '2021-06-30', department='Dept', group='G', country='Germany')
    after = _row(5, 'KIT', '2020-01-01', '2022-01-01', group='G', country='Germany')
    session = _Session(_Res(200, [current]), _Res(200, True), _Res(200, [after]))
    aff = _person(session).update_affiliation(5, department=None, to='2022-01')
    method, url, kw = session.calls[1]
    assert (method, url) == ('put', '/api/v1/affiliations')
    assert kw['data'] == {'id': 5, 'organization': 'KIT', 'group': 'G', 'country': 'Germany', 'from': '2020-01',
                          'to': '2022-01'}
    assert aff.to_date == '2022-01-01' and aff.department is None


def test_update_affiliation_errors():
    with pytest.raises(LookupError, match='not one of your'):
        _person(_Session(_Res(200, [_row(1)]))).update_affiliation(9, group='x')
    for bad in ({'from_': None}, {'to': None}):
        session = _Session()
        with pytest.raises(ValueError, match='cannot clear the period'):
            _person(session).update_affiliation(1, **bad)
        assert session.calls == []
    with pytest.raises(ValueError, match='organization'):
        _person(_Session(_Res(200, [_row(1)]))).update_affiliation(1, organization=' ')
    with pytest.raises(ValueError, match='YYYY-MM'):
        _person(_Session(_Res(200, [_row(1)]))).update_affiliation(1, to='soon')


def test_delete_affiliation():
    session = _Session(_Res(200, [_row(4)]), _Res(200, None, ''))
    _person(session).delete_affiliation(4)
    assert session.calls[1][:2] == ('delete', '/api/v1/affiliations/4')
    with pytest.raises(LookupError):
        _person(_Session(_Res(200, [_row(4)]))).delete_affiliation(Affiliation(id=8))
    with pytest.raises(ChemotionServerError):
        _person(_Session(_Res(200, [_row(4)]), _Res(500, None, 'boom'))).delete_affiliation(4)


# ---- client additions G20: notifications

MESSAGES = {'messages': [{'id': 1, 'is_ack': 0}, {'id': 5, 'is_ack': 0}, {'id': 3, 'is_ack': 1}]}


def test_list_messages_sorts_newest_first_and_sends_the_state():
    session = _Session(_Res(200, MESSAGES))
    assert [m['id'] for m in notifications.list_messages(session, 9)] == [5, 3, 1]
    assert session.calls == [('get', '/api/v1/messages/list', {'params': {'is_ack': 9}})]
    with pytest.raises(ValueError):
        notifications.list_messages(session, 3)
    with pytest.raises(ConnectionError):
        notifications.list_messages(_Session(_Res(500, None, 'x')))


def test_channels_use_the_subscription_route_and_fall_back_when_it_fails():
    rows = {'channels': [{'id': 4, 'subject': 'S', 'msg_template': {'data': 'x'}, 'user_id': 7},
                         {'id': 5, 'subject': 'T', 'msg_template': None, 'user_id': None}]}
    assert notifications.channels(_Session(_Res(200, rows))) == [
        {'id': 4, 'subject': 'S', 'msg_template': {'data': 'x'}, 'subscribed': True},
        {'id': 5, 'subject': 'T', 'msg_template': None, 'subscribed': False}]
    # ELN 4.0.2 answers channels_user with a server error: list the channels, subscription unknown
    session = _Session(_Res(500, None, 'column channels.channels does not exist'),
                       _Res(200, {'channels': [{'id': 4, 'subject': 'S', 'channel_type': 8}]}))
    assert notifications.channels(session) == [{'id': 4, 'subject': 'S', 'msg_template': None, 'subscribed': None}]
    assert session.calls[1] == ('get', '/api/v1/messages/channels', {'params': {'channel_type': 8}})
    with pytest.raises(ConnectionError):
        notifications.channels(_Session(_Res(401, None, 'no')))


def test_acknowledge_sends_ids_and_names_foreign_ones():
    session = _Session(_Res(200, {'ack': [{'id': 1, 'is_ack': 2}, {'id': 5, 'is_ack': 2}]}))
    done = notifications.acknowledge(session, [1, 5, 1], archive=True)
    assert [d['id'] for d in done] == [1, 5]
    assert session.calls == [('put', '/api/v1/messages/ack', {'data': {'ids': [1, 5], 'archive': True}})]
    with pytest.raises(LookupError, match=r'\[9\]'):
        notifications.acknowledge(_Session(_Res(200, {'ack': [{'id': 1, 'is_ack': 1}]})), [1, 9])
    with pytest.raises(ValueError):
        notifications.acknowledge(_Session(), [])


def test_set_subscription_and_its_hint():
    session = _Session(_Res(201, {'id': 1}))
    assert notifications.set_subscription(session, 4, True) == {'channel_id': 4, 'subscribed': True}
    assert session.calls == [('post', '/api/v1/messages/subscribe', {'data': {'channel_id': 4, 'subscribe': True}})]
    with pytest.raises(ChemotionServerError, match='may already be subscribed'):
        notifications.set_subscription(_Session(_Res(500, None, 'dup')), 4, True)
    with pytest.raises(ChemotionServerError, match='may not be subscribed'):
        notifications.set_subscription(_Session(_Res(500, None, 'nil')), 4, False)


def test_instance_methods_delegate():
    con = _Session(_Res(200, MESSAGES), _Res(200, {'ack': [{'id': 1}]}), _Res(201, {}))
    inst = Instance.__new__(Instance)
    inst._con = con
    assert [m['id'] for m in inst.notifications(0)] == [5, 3, 1]
    assert inst.acknowledge_notifications([1]) == [{'id': 1}]
    assert inst.set_channel_subscription(2, False) == {'channel_id': 2, 'subscribed': False}


def test_job_notification_helpers_are_untouched():
    # CONTRIBUTING rule 7: the job poller still reads every state and filters by channel subject
    session = _Session(_Res(200, {'messages': [{'id': 1, 'subject': 'Import', 'content': {}},
                                               {'id': 2, 'subject': 'Other', 'content': {}}]}))
    assert [m['id'] for m in notifications.notifications(session, ['Import'])] == [1]
    assert session.calls[0][2] == {'params': {'is_ack': 9}}


def test_change_members_names_what_was_changed_before_a_failure():
    calls = []

    def demote(member):
        if member == 3:
            raise ValueError('422 last admin')
        calls.append(member)

    group = SimpleNamespace(remove_user_by_id=None, promote_admin=None, demote_admin=demote)
    with pytest.raises(RuntimeError, match=r'member 3 failed \(422 last admin\); already changed \(demote\): \[2\]'):
        data.change_members(group, [2, 3, 4], 'demote')
    assert calls == [2]


# ---- review fixes of PR 83

def test_update_affiliation_refuses_a_field_the_eln_did_not_clear():
    # The ELN reuses the shared record matching the non-empty fields, so the department stays set.
    current = _row(5, 'KIT', '2020-01-01', '2021-06-30', department='Chem')
    session = _Session(_Res(200, [current]), _Res(200, True), _Res(200, [current]))
    with pytest.raises(ValueError, match='department'):
        _person(session).update_affiliation(5, department=None)


def test_group_after_removal_when_you_left_the_group():
    person = SimpleNamespace(get_groups=lambda: [SimpleNamespace(id=1)])
    assert data.group_after_removal(person, 4) == {'id': 4, 'left': True}


def test_check_profile_saved_ignores_the_positions_the_eln_renumbers():
    profile = SimpleNamespace(data={'layout_detail_sample': {'properties': 1, 'qc': 2, 'analyses': 3}})
    assert data.check_profile_saved(profile, 'layout_detail_sample', {'qc': 1})['key'] == 'layout_detail_sample'
    hidden = SimpleNamespace(data={'layout_detail_sample': {'properties': 1, 'qc': -1}})
    with pytest.raises(ValueError):
        data.check_profile_saved(hidden, 'layout_detail_sample', {'qc': 1})
