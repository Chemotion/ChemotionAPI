"""Live checks of the administration tools (M8.1): each snippet runs against the test ELN as the administrator.

Write actions work only on objects the test creates itself, named with the ``zz_m8_`` prefix, and remove them in
the fixture teardown (an ELN user account can only be soft-deleted; the test leaves it deleted). Nothing that
exists on the stack is changed: the default disk space and the feature switch the test touches are set to the
value they have, background tasks and jobs are never started, and ontology terms are not switched.
"""
import json
import random
import string

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api import Instance
from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments

pytestmark = pytest.mark.integration

PASSWORD = 'QWEasd123!"§'


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


def _abbr() -> str:
    return ''.join(random.choices(string.ascii_uppercase, k=4))


@pytest.fixture(scope='module')
def admin_instance(config_login):
    return Instance(config_login['ELN_URL']).login(config_login['ELN_ADMIN_USER'], config_login['ELN_ADMIN_PASS'])


@pytest.fixture()
def person(admin_instance):
    """A person account the test created; soft-deleted afterwards."""
    abbr = _abbr()
    user = run_tool('admin_users', {'action': 'create', 'first_name': 'zz_m8_user', 'last_name': f'Tmp{abbr}',
                                    'name_abbreviation': abbr, 'password': PASSWORD,
                                    'email': f'zz-m8-{abbr.lower()}@temp.example'}, admin_instance)
    try:
        yield user
    finally:
        adm = admin_instance.get_user()
        try:
            adm.delete_user(user['id'], confirm=abbr)
        except ValueError as e:  # already deleted by the test
            print('cleanup:', e)


# ---- admin_users

def test_create_find_update_lock_delete_restore(admin_instance, person):
    json.dumps(person)
    abbr = person['name_abbreviation']
    assert person['name'].startswith('zz_m8_user') and person['type'] == 'Person'
    found = run_tool('admin_users', {'action': 'find', 'name': f'Tmp{abbr}', 'types': ['Person']}, admin_instance)
    assert [u['id'] for u in found] == [person['id']]
    updated = run_tool('admin_users', {'action': 'update', 'id': person['id'], 'fields': {'first_name': 'zz_m8_new'}},
                       admin_instance)
    assert updated['id'] == person['id'] and 'zz_m8_new' in updated.get('first_name', updated.get('name', ''))
    assert run_tool('admin_users', {'action': 'lock', 'id': person['id']}, admin_instance)['id'] == person['id']
    assert run_tool('admin_users', {'action': 'unlock', 'id': person['id']}, admin_instance)['id'] == person['id']
    # the new account can log in with the password given at creation
    Instance(admin_instance.host_url).login(abbr, PASSWORD)

    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('admin_users', {'action': 'delete', 'id': person['id'], 'name_abbreviation': abbr}, admin_instance)
    with pytest.raises(ValueError, match='pass confirm'):  # the client's own guard: a wrong abbreviation
        run_tool('admin_users', {'action': 'delete', 'id': person['id'], 'name_abbreviation': 'WRNG',
                                 'confirm': True}, admin_instance)
    out = run_tool('admin_users', {'action': 'delete', 'id': person['id'], 'name_abbreviation': abbr, 'confirm': True},
                   admin_instance)
    assert out == {'action': 'delete', 'id': person['id']}
    assert run_tool('admin_users', {'action': 'find', 'name': f'Tmp{abbr}'}, admin_instance) == []
    restored = run_tool('admin_users', {'action': 'restore', 'name_abbreviation': abbr}, admin_instance)
    assert restored['status'] == 'success'
    assert [u['id'] for u in run_tool('admin_users', {'action': 'find', 'name': f'Tmp{abbr}'},
                                      admin_instance)] == [person['id']]


def test_default_space_is_read_and_set_to_its_own_value(admin_instance):
    before = run_tool('admin_users', {'action': 'default_space'}, admin_instance)
    assert isinstance(before['default_allocated_space_mb'], int)
    after = run_tool('admin_users', {'action': 'set_default_space', 'megabytes': before['default_allocated_space_mb']},
                     admin_instance)
    assert after == before


def test_restore_of_an_unknown_account_fails_clearly(admin_instance):
    with pytest.raises(LookupError):
        run_tool('admin_users', {'action': 'restore', 'name_abbreviation': 'ZZNOPE'}, admin_instance)


def test_admin_tools_refuse_a_non_administrator(logged_in_instance):
    with pytest.raises(PermissionError, match='administrator login'):
        run_tool('admin_users', {'action': 'default_space'}, logged_in_instance)
    with pytest.raises(PermissionError, match='administrator login'):
        run_tool('admin_system', {'action': 'disk_usage'}, logged_in_instance)


# ---- admin_user_access

def test_user_access_rights_two_factor_and_password(admin_instance, person):
    uid, abbr = person['id'], person['name_abbreviation']
    out = run_tool('admin_user_access', {'action': 'set_rights', 'user_id': uid, 'molecule_editor': True,
                                         'generic_segments_admin': True}, admin_instance)
    assert out['action'] == 'set_rights' and out['user_id'] == uid
    json.dumps(out)
    link = run_tool('admin_user_access', {'action': 'two_factor_link', 'user_id': uid}, admin_instance)
    assert link['user_id'] == uid and link['link'].startswith('http')
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('admin_user_access', {'action': 'disable_two_factor', 'user_id': uid}, admin_instance)
    assert run_tool('admin_user_access', {'action': 'disable_two_factor', 'user_id': uid, 'confirm': True},
                    admin_instance) == {'action': 'disable_two_factor', 'user_id': uid}
    reset = run_tool('admin_user_access', {'action': 'reset_password', 'user_id': uid, 'confirm': True},
                     admin_instance)
    assert reset['id'] == uid and len(reset['password']) >= 8
    Instance(admin_instance.host_url).login(abbr, reset['password'])
    chosen = run_tool('admin_user_access', {'action': 'reset_password', 'user_id': uid, 'password': PASSWORD,
                                            'confirm': True}, admin_instance)
    assert chosen == {'id': uid, 'password': PASSWORD}


# ---- admin_groups

def test_group_lifecycle(admin_instance, person):
    abbr = _abbr()
    group = run_tool('admin_groups', {'action': 'create', 'first_name': 'zz_m8_group', 'last_name': 'Tmp',
                                      'name_abbreviation': f'G{abbr}'}, admin_instance)
    gid = group['id']
    try:
        json.dumps(group)
        assert group['name_abbreviation'] == f'G{abbr}'
        assert gid in {g['id'] for g in run_tool('admin_groups', {'action': 'list', 'name': f'G{abbr}'}, admin_instance)}
        added = run_tool('admin_groups', {'action': 'add_members', 'group_id': gid, 'user_ids': [person['id']]},
                         admin_instance)
        assert person['id'] in {u['id'] for u in added['users']}
        promoted = run_tool('admin_groups', {'action': 'set_admin', 'group_id': gid, 'user_id': person['id'],
                                             'admin': True}, admin_instance)
        assert person['id'] in {u['id'] for u in promoted['admins']}
        removed = run_tool('admin_groups', {'action': 'remove_members', 'group_id': gid, 'user_ids': [person['id']]},
                           admin_instance)
        assert person['id'] not in {u['id'] for u in removed['users']}
        with pytest.raises(ValueError, match='confirm'):
            run_tool('admin_groups', {'action': 'delete', 'group_id': gid, 'name_abbreviation': 'WRNG',
                                      'confirm': True}, admin_instance)
    finally:
        out = run_tool('admin_groups', {'action': 'delete', 'group_id': gid, 'name_abbreviation': f'G{abbr}',
                                        'confirm': True}, admin_instance)
    assert out == {'action': 'delete', 'id': gid}
    assert gid not in {g['id'] for g in run_tool('admin_groups', {'action': 'list'}, admin_instance)}


# ---- admin_devices

def test_device_lifecycle(admin_instance, person):
    abbr = 'Z' + ''.join(random.choices(string.ascii_uppercase, k=3))
    device = run_tool('admin_devices', {'action': 'create', 'name': f'zz_m8_device {abbr}',
                                        'name_abbreviation': abbr, 'serial_number': 'ZZ-1'}, admin_instance)
    did = device['id']
    try:
        json.dumps(device)
        assert device['name_abbreviation'] == abbr
        assert [d['id'] for d in run_tool('admin_devices', {'action': 'list', 'name': f'zz_m8_device {abbr}'},
                                          admin_instance)] == [did]
        assert run_tool('admin_devices', {'action': 'get', 'device_id': did}, admin_instance)['serial_number'] == 'ZZ-1'
        updated = run_tool('admin_devices', {'action': 'update', 'device_id': did,
                                             'fields': {'people': [person['id']], 'datacollector_method':
                                                        'filewatchersftp', 'datacollector_host': '127.0.0.1',
                                                        'datacollector_user': 'nobody', 'datacollector_dir': '/data',
                                                        'datacollector_authentication': 'password'}}, admin_instance)
        assert updated['datacollector_host'] == '127.0.0.1'
        assert 'novnc_password' not in json.dumps(updated) or updated['novnc_password'] in (True, False)
        sftp = run_tool('admin_devices', {'action': 'test_sftp', 'device_id': did, 'host': '127.0.0.1',
                                          'user': 'nobody'}, admin_instance)
        assert sftp['status'] == 'error'
        assert isinstance(run_tool('admin_devices', {'action': 'local_collectors'}, admin_instance), list)
        assert run_tool('admin_devices', {'action': 'get_metadata', 'device_id': did}, admin_instance) is None
        meta = run_tool('admin_devices', {'action': 'save_metadata', 'device_id': did,
                                          'metadata': {'name': 'zz_m8_meta', 'description': 'NMR'}}, admin_instance)
        assert meta['description'] == 'NMR'
        assert run_tool('admin_devices', {'action': 'remove_user', 'device_id': did, 'user_id': person['id']},
                        admin_instance)['user_id'] == person['id']
        with pytest.raises(LookupError):  # access is gone
            run_tool('admin_devices', {'action': 'remove_user', 'device_id': did, 'user_id': person['id']},
                     admin_instance)
        with pytest.raises(ValueError, match='pass confirm'):
            run_tool('admin_devices', {'action': 'delete', 'device_id': did, 'name_abbreviation': 'WRNG',
                                       'confirm': True}, admin_instance)
    finally:
        out = run_tool('admin_devices', {'action': 'delete', 'device_id': did, 'name_abbreviation': abbr,
                                         'confirm': True}, admin_instance)
    assert out == {'action': 'delete', 'device_id': did}
    assert run_tool('admin_devices', {'action': 'list', 'name': f'zz_m8_device {abbr}'}, admin_instance) == []


# ---- admin_system

def test_system_reads(admin_instance):
    disk = run_tool('admin_system', {'action': 'disk_usage'}, admin_instance)
    assert 0 <= disk['percent_used'] <= 100 and disk['mb_available'] > 0
    jobs = run_tool('admin_system', {'action': 'jobs'}, admin_instance)
    json.dumps(jobs)
    assert all('id' in j and 'handler' not in j for j in jobs)
    matrices = run_tool('admin_system', {'action': 'matrices'}, admin_instance)
    assert {'computedProp', 'reactionPrediction'} <= {m['name'] for m in matrices}


def test_update_matrix_with_its_own_label(admin_instance):
    matrix = next(m for m in run_tool('admin_system', {'action': 'matrices'}, admin_instance) if m['label'])
    out = run_tool('admin_system', {'action': 'update_matrix', 'matrix_id': matrix['id'],
                                    'fields': {'label': matrix['label']}}, admin_instance)
    assert out['id'] == matrix['id'] and out['label'] == matrix['label']
    with pytest.raises(LookupError):
        run_tool('admin_system', {'action': 'restart_job', 'job_id': 2_000_000_000}, admin_instance)


def test_spectra_layouts_need_the_spectra_service(admin_instance):
    try:
        layouts = run_tool('admin_system', {'action': 'spectra_layouts'}, admin_instance)
    except ConnectionError as e:
        pytest.skip(f'the spectra service is not available on this ELN: {e}')
    json.dumps(layouts)


# ---- admin_support_links

def test_support_link_lifecycle(admin_instance):
    link = run_tool('admin_support_links', {'action': 'add', 'label': 'zz_m8_help', 'url': 'https://example.org/zz'},
                    admin_instance)
    try:
        assert link['label'] == 'zz_m8_help'
        assert link['id'] in {x['id'] for x in run_tool('admin_support_links', {'action': 'list'}, admin_instance)}
        out = run_tool('admin_support_links', {'action': 'update', 'link_id': link['id'], 'fields': {'position': 3}},
                       admin_instance)
        assert out['position'] == 3
    finally:
        done = run_tool('admin_support_links', {'action': 'delete', 'link_id': link['id'], 'confirm': True},
                        admin_instance)
    assert done == {'action': 'delete', 'link_id': link['id']}
    assert link['id'] not in {x['id'] for x in run_tool('admin_support_links', {'action': 'list'}, admin_instance)}


# ---- admin_ontologies

def test_ontology_import_checks_the_file_before_anything_is_replaced(admin_instance, tmp_path):
    with pytest.raises(ValueError, match='owl'):
        run_tool('admin_ontologies', {'action': 'import_terms', 'owl_file': str(tmp_path / 'x.txt'), 'confirm': True},
                 admin_instance)
    with pytest.raises(FileNotFoundError):
        run_tool('admin_ontologies', {'action': 'import_terms', 'owl_file': str(tmp_path / 'zz_m8.owl'),
                                      'confirm': True}, admin_instance)
    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('admin_ontologies', {'action': 'import_terms', 'owl_file': str(tmp_path / 'zz_m8.owl')},
                 admin_instance)


@pytest.mark.skip(reason='set_terms rewrites the ELN-wide term lists of an ontology; it is not run on a shared stack')
def test_ontology_terms_are_not_switched_live():
    """Rendered and validated offline only (tests/unit/test_mcp_ext_admin.py)."""


# ---- edit_predefined_text_templates

def test_predefined_template_lifecycle(admin_instance):
    name = f'zz_m8_{_abbr().lower()}'
    created = run_tool('edit_predefined_text_templates', {'action': 'create', 'name': name, 'text': 'first'},
                       admin_instance)
    try:
        assert created['name'] == name and created['text'] == 'first'
        changed = run_tool('edit_predefined_text_templates', {'action': 'change', 'name': name, 'text': 'second'},
                           admin_instance)
        assert changed['id'] == created['id'] and changed['text'] == 'second'
        assert name in admin_instance.text_templates().predefined_names()
    finally:
        done = run_tool('edit_predefined_text_templates', {'action': 'delete', 'name': name, 'confirm': True},
                        admin_instance)
    assert done == {'action': 'delete', 'name': name}
    assert name not in admin_instance.text_templates().predefined_names()
    with pytest.raises(LookupError):
        run_tool('edit_predefined_text_templates', {'action': 'change', 'name': name, 'text': 'x'}, admin_instance)


def test_own_toolbar_is_set_and_read_back(admin_instance, person):
    """Uses the throwaway account's own toolbar; the administrator's is not touched."""
    own = Instance(admin_instance.host_url).login(person['name_abbreviation'], PASSWORD)
    default = run_tool('edit_predefined_text_templates', {'action': 'toolbar', 'element_type': 'sample'}, own)
    assert isinstance(default, dict)
    groups = {'_toolbar': ['esi', 'ir'], 'MS': ['hr']}
    assert run_tool('edit_predefined_text_templates', {'action': 'set_toolbar', 'element_type': 'sample',
                                                       'groups': groups}, own) == groups
    assert run_tool('edit_predefined_text_templates', {'action': 'toolbar', 'element_type': 'sample'}, own) == groups


def test_predefined_templates_refuse_an_ordinary_user(logged_in_instance):
    with pytest.raises(PermissionError):
        run_tool('edit_predefined_text_templates', {'action': 'create', 'name': 'zz_m8_denied', 'text': 'x'},
                 logged_in_instance)
