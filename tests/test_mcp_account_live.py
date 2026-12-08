"""Live checks of the account tools (M5.2): each snippet runs against the test ELN as the test user.

The tests change the test user's own account and put everything back in ``finally``/fixture teardown: display
flags and profile data, Ketcher settings, counters, affiliations, personal text templates, groups, channel
subscriptions and notifications (the test's own messages end up archived: the ELN cannot delete them). The
password, two-factor login and API tokens are never touched.
"""
import json
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.connection import ChemotionServerError
from chemotion_api.mcp.catalog import InvalidArguments


def _word() -> str:
    return 'mcp' + uuid.uuid4().hex[:8]


@pytest.fixture()
def instance(logged_in_instance):
    return logged_in_instance


# ---- get_account

def test_get_account_identity_and_every_part(instance):
    user = instance.get_user()
    base = run_tool('get_account', {}, instance)
    assert (base['id'], base['email'], base['initials'], base['user_type']) == (user.id, user.email, user.initials,
                                                                               'Person')
    assert base['counters'] == user.counters and 'profile' not in base
    full = run_tool('get_account', {'parts': ['profile', 'affiliations', 'groups', 'labels', 'security', 'ketcher',
                                              'inventory']}, instance)
    json.dumps(full)
    profile = instance.profile()
    assert full['profile']['curation'] == profile.curation
    assert full['profile']['show_sample_name'] == profile.show_sample_name
    assert set(full['profile']['data']) == set(profile.data)
    assert full['profile']['data']['chmo'] == {'entries': len(profile.data['chmo'])}  # the long term list is cut
    assert full['affiliations'] == run_tool('get_account', {'parts': ['affiliations']}, instance)['affiliations']
    assert [g['id'] for g in full['groups']] == [g.id for g in user.get_groups()]
    assert {x['id'] for x in full['labels']} == {x.id for x in instance.get_user_labels()}
    assert full['security'] == {'two_factor_enabled': instance.two_factor_enabled(), 'api_tokens': [
        {'id': t.id, 'name': t.name, 'expires_at': t.expires_at, 'revoked': t.revoked}
        for t in instance.api_tokens()]}
    assert 'chemtoken' not in json.dumps(full) and 'password' not in json.dumps(full).lower()
    assert full['ketcher'] == instance.ketcher_options()
    assert set(full['inventory']) == {'inventories', 'collections_without_inventory'}


# ---- update_account_settings

def test_display_flags_are_changed_and_restored(instance):
    before = instance.profile()
    original = {k: getattr(before, k) for k in ('show_external_name', 'show_sample_name', 'show_sample_short_label',
                                                'curation')}
    try:
        for key in ('show_external_name', 'show_sample_name', 'show_sample_short_label'):
            new = not original[key]
            out = run_tool('update_account_settings', {'setting': 'display_flag', 'key': key, 'value': new}, instance)
            assert out == {'setting': 'display_flag', 'key': key, 'value': new}
            assert getattr(instance.profile(), key) is new
        out = run_tool('update_account_settings', {'setting': 'display_flag', 'key': 'curation',
                                                  'value': 1 if original['curation'] != 1 else 2}, instance)
        assert instance.profile().curation == out['value'] != original['curation']
    finally:
        restored = instance.profile()
        for key, value in original.items():
            setattr(restored, key, value)
        restored.save()
    after = instance.profile()
    assert {k: getattr(after, k) for k in original} == original


def test_display_flag_rejects_bad_values(instance):
    for args in ({'key': 'curation', 'value': 7}, {'key': 'show_sample_name', 'value': 1},
                 {'key': 'password', 'value': True}, {'key': 'curation'}):
        with pytest.raises(InvalidArguments):
            run_tool('update_account_settings', {'setting': 'display_flag'} | args, instance)


def test_profile_data_is_stored_and_unstored_keys_fail(instance):
    original = instance.profile().data.get('inbox_auto')
    try:
        new = not original
        out = run_tool('update_account_settings', {'setting': 'profile_data', 'key': 'inbox_auto', 'value': new},
                       instance)
        assert out == {'setting': 'profile_data', 'key': 'inbox_auto', 'value': new}
        assert instance.profile().data['inbox_auto'] is new
        assert run_tool('get_account', {'parts': ['profile']}, instance)['profile']['data']['inbox_auto'] is new
        # a layout detail of a klass that does not exist is dropped by the ELN without an error: the tool says so
        with pytest.raises(ValueError, match='did not store'):
            run_tool('update_account_settings', {'setting': 'profile_data', 'key': f'layout_detail_{_word()}',
                                                'value': {'a': 1}}, instance)
        for bad in ({'key': 'chmo', 'value': {}}, {'key': 'inbox_auto', 'value': 'yes'},
                    {'key': 'layout', 'value': 3}):
            with pytest.raises(InvalidArguments):
                run_tool('update_account_settings', {'setting': 'profile_data'} | bad, instance)
    finally:
        instance_profile = instance.profile()
        instance_profile.data['inbox_auto'] = bool(original)
        instance_profile.save()
    assert instance.profile().data['inbox_auto'] is bool(original)


def test_ketcher_options_are_replaced_and_restored(instance):
    original = instance.ketcher_options()
    try:
        wanted = dict(original, showAtomIds=not original.get('showAtomIds', False))
        out = run_tool('update_account_settings', {'setting': 'ketcher_options', 'value': wanted}, instance)
        assert out['setting'] == 'ketcher_options' and out['value'] == instance.ketcher_options()
        assert instance.ketcher_options()['showAtomIds'] is wanted['showAtomIds']
    finally:
        instance.save_ketcher_options(original)
    assert instance.ketcher_options() == original


def test_short_label_counter(instance):
    key = 'val8e3da5'  # a counter of a generic klass the seed made: nothing else counts on it
    counters = instance.get_user().counters
    if key not in counters:
        pytest.skip('the seeded generic counter is not there')
    was = counters[key]
    try:
        out = run_tool('update_account_settings', {'setting': 'short_label_counter', 'key': key, 'value': 41},
                       instance)
        assert out['setting'] == 'short_label_counter' and out['was'] == was and str(out['value']) == '41'
        assert str(instance.get_user().counters[key]) == '41'
        with pytest.raises(LookupError, match='No counter'):
            run_tool('update_account_settings', {'setting': 'short_label_counter', 'key': _word(), 'value': 1},
                     instance)
        assert set(instance.get_user().counters) == set(counters)
    finally:
        instance.set_short_label_counter(key, int(was))
    assert str(instance.get_user().counters[key]) == str(was)


def test_reaction_short_label(instance):
    user = instance.get_user()
    prefix, count = user.reaction_name_prefix, int(user.counters['reactions'])
    try:
        out = run_tool('update_account_settings', {'setting': 'reaction_short_label', 'prefix': 'RMC',
                                                  'count': count}, instance)
        assert out == {'setting': 'reaction_short_label', 'prefix': 'RMC', 'count': count}
        now = instance.get_user()
        assert now.reaction_name_prefix == 'RMC' and int(now.counters['reactions']) == count
    finally:
        instance.set_reaction_short_label(prefix, int(instance.get_user().counters['reactions']))
    assert instance.get_user().reaction_name_prefix == prefix


def test_inventory_label(instance_with_collection):
    instance = instance_with_collection['instance']
    collection = instance_with_collection['main_collection']
    word = _word()
    out = run_tool('update_account_settings', {'setting': 'inventory_label', 'prefix': word[:8].upper(),
                                              'name': word, 'counter': 3, 'collection_ids': [collection.id]},
                   instance)
    assert out['setting'] == 'inventory_label' and out['counter'] == 3 and out['name'] == word
    (row,) = out['collections']
    assert row['id'] == collection.id and row['inventory_id']
    inventories = run_tool('get_account', {'parts': ['inventory']}, instance)['inventory']['inventories']
    mine = next(i for i in inventories if i['inventory_id'] == row['inventory_id'])
    assert collection.id in {c['id'] for c in mine['collections']}
    with pytest.raises(InvalidArguments):
        run_tool('update_account_settings', {'setting': 'inventory_label', 'prefix': 'P', 'name': 'n', 'counter': 1,
                                            'collection_ids': []}, instance)


# ---- edit_affiliations

def test_affiliation_add_change_delete(instance):
    org = _word()
    ids = []
    try:
        added = run_tool('edit_affiliations', {'action': 'add', 'organization': org, 'department': 'Dept',
                                              'country': 'Germany', 'from': '2020-01', 'to': '2021-06'}, instance)
        ids.append(added['id'])
        assert added == {'id': added['id'], 'organization': org, 'department': 'Dept', 'group': None,
                         'country': 'Germany', 'from': '2020-01', 'to': '2021-06'}
        assert added in run_tool('get_account', {'parts': ['affiliations']}, instance)['affiliations']

        changed = run_tool('edit_affiliations', {'action': 'change', 'id': added['id'], 'group': 'Team A',
                                                 'department': None, 'to': '2022-02'}, instance)
        assert changed == added | {'group': 'Team A', 'department': None, 'to': '2022-02'}
        stored = next(a for a in instance.get_affiliations() if a.id == added['id'])
        assert (stored.group, stored.department, stored.country, stored.from_date[:7], stored.to_date[:7]) == (
            'Team A', None, 'Germany', '2020-01', '2022-02')
        renamed = run_tool('edit_affiliations', {'action': 'change', 'id': added['id'],
                                                 'organization': org + 'b'}, instance)
        assert renamed['organization'] == org + 'b' and renamed['group'] == 'Team A'

        with pytest.raises(InvalidArguments, match='confirm'):
            run_tool('edit_affiliations', {'action': 'delete', 'id': added['id']}, instance)
        assert added['id'] in {a.id for a in instance.get_affiliations()}
        with pytest.raises(LookupError, match='not one of your'):
            run_tool('edit_affiliations', {'action': 'change', 'id': 2_000_000, 'group': 'x'}, instance)

        gone = run_tool('edit_affiliations', {'action': 'delete', 'id': added['id'], 'confirm': True}, instance)
        assert gone == {'action': 'delete', 'id': added['id']}
        assert added['id'] not in {a.id for a in instance.get_affiliations()}
        with pytest.raises(LookupError):
            run_tool('edit_affiliations', {'action': 'delete', 'id': added['id'], 'confirm': True}, instance)
    finally:
        mine = instance.get_user()
        for aff in mine.get_affiliations():
            if aff.id in ids or (aff.organization or '').startswith(org):
                mine.delete_affiliation(aff)
    assert not [a for a in instance.get_affiliations() if (a.organization or '').startswith(org)]


def test_affiliation_refuses_bad_input(instance):
    with pytest.raises(ValueError, match='organization'):
        run_tool('edit_affiliations', {'action': 'add', 'organization': '   '}, instance)
    for bad in ({'action': 'add', 'organization': 'X', 'from': '2020-1'}, {'action': 'add'}):
        with pytest.raises(InvalidArguments):
            run_tool('edit_affiliations', bad, instance)


# ---- edit_group

def test_group_lifecycle(instance):
    people = instance.find_user_by_name('Julia')
    if not people:
        pytest.skip('the seeded second user is not there')
    other = people[0]
    word = _word()
    abbr = 'T' + uuid.uuid4().hex[:4].upper()
    person = instance.get_user()
    created = None
    try:
        created = run_tool('edit_group', {'action': 'create', 'first_name': f'Mcp {word}', 'last_name': 'Group',
                                         'name_abbreviation': abbr, 'email': f'{word}@example.org'}, instance)
        assert created['name'] == f'Mcp {word} Group' and created['name_abbreviation'] == abbr
        assert [u['id'] for u in created['users']] == [person.id] and [a['id'] for a in created['admins']] == [person.id]
        gid = created['id']
        assert gid in [g['id'] for g in run_tool('get_account', {'parts': ['groups']}, instance)['groups']]

        added = run_tool('edit_group', {'action': 'add_members', 'group_id': gid, 'user_names': [other.name]},
                         instance)
        assert {u['id'] for u in added['users']} == {person.id, other.id}
        with pytest.raises(LookupError, match='exactly one'):
            run_tool('edit_group', {'action': 'add_members', 'group_id': gid, 'user_names': [_word()]}, instance)

        promoted = run_tool('edit_group', {'action': 'set_admin', 'group_id': gid, 'admin': True,
                                          'user_ids': [other.id]}, instance)
        assert {a['id'] for a in promoted['admins']} == {person.id, other.id}
        demoted = run_tool('edit_group', {'action': 'set_admin', 'group_id': gid, 'admin': False,
                                         'user_ids': [other.id]}, instance)
        assert [a['id'] for a in demoted['admins']] == [person.id]

        removed = run_tool('edit_group', {'action': 'remove_members', 'group_id': gid, 'user_ids': [other.id]},
                           instance)
        assert [u['id'] for u in removed['users']] == [person.id]

        with pytest.raises(InvalidArguments, match='confirm'):
            run_tool('edit_group', {'action': 'delete', 'group_id': gid}, instance)
        assert gid in [g.id for g in person.get_groups()]
        assert run_tool('edit_group', {'action': 'delete', 'group_id': gid, 'confirm': True}, instance) == {
            'action': 'delete', 'group_id': gid}
        assert gid not in [g.id for g in person.get_groups()]
        with pytest.raises(LookupError, match='not in a group'):
            run_tool('edit_group', {'action': 'delete', 'group_id': gid, 'confirm': True}, instance)
        created = None
    finally:
        for group in person.get_groups():
            if group.initials == abbr:
                group.delete()
    assert abbr not in [g.initials for g in person.get_groups()]


def test_group_create_with_members_at_once(instance):
    people = instance.find_user_by_name('Julia')
    if not people:
        pytest.skip('the seeded second user is not there')
    person = instance.get_user()
    abbr = 'U' + uuid.uuid4().hex[:4].upper()
    try:
        made = run_tool('edit_group', {'action': 'create', 'first_name': 'Mcp', 'last_name': abbr,
                                      'name_abbreviation': abbr, 'user_ids': [people[0].id]}, instance)
        assert {u['id'] for u in made['users']} == {person.id, people[0].id}
        with pytest.raises(ValueError, match='refused'):  # a second group with the same abbreviation
            run_tool('edit_group', {'action': 'create', 'first_name': 'Mcp', 'last_name': abbr + 'x',
                                   'name_abbreviation': abbr}, instance)
    finally:
        for group in person.get_groups():
            if group.initials == abbr:
                group.delete()


# ---- notifications

def _send_self(instance, text):
    res = instance._con.post('/api/v1/messages/new', data={'channel_id': 8, 'content': text})
    assert res.status_code == 201, res.text


def test_notifications_list_ack_archive(instance):
    word = _word()
    texts = [f'{word} one', f'{word} two', f'{word} three']
    for t in texts:
        _send_self(instance, t)
    try:
        out = run_tool('list_notifications', {'status': 'unread', 'limit': 200}, instance)
        mine = [n for n in out['notifications'] if n['text'].startswith(word)]
        assert sorted(n['text'] for n in mine) == sorted(texts)
        assert all(n['status'] == 'unread' and n['is_ack'] == 0 and n['subject'] == 'Send Individual Users'
                   and n['sender'] for n in mine)
        assert [n['id'] for n in out['notifications']] == sorted((n['id'] for n in out['notifications']), reverse=True)
        assert out['total'] >= 3
        assert out['channels'] and {'id', 'subject', 'msg_template', 'subscribed'} == set(out['channels'][0])
        json.dumps(out)
        assert run_tool('list_notifications', {'limit': 1, 'with_channels': False}, instance).keys() == {
            'notifications', 'total'}
        first, second, third = (n['id'] for n in sorted(mine, key=lambda n: n['text']))

        done = run_tool('update_notifications', {'action': 'ack', 'ids': [first]}, instance)
        assert done == {'action': 'ack', 'ids': [first], 'is_ack': [1]}
        read_ids = [n['id'] for n in run_tool('list_notifications', {'status': 'read', 'limit': 500},
                                              instance)['notifications']]
        unread_ids = [n['id'] for n in run_tool('list_notifications', {'limit': 500}, instance)['notifications']]
        assert first in read_ids and first not in unread_ids and second in unread_ids

        done = run_tool('update_notifications', {'action': 'archive', 'ids': [second, first]}, instance)
        assert sorted(done['ids']) == sorted([first, second]) and done['is_ack'] == [2, 2]
        archived = run_tool('list_notifications', {'status': 'archived', 'limit': 500}, instance)['notifications']
        assert {first, second} <= {n['id'] for n in archived} and third not in {n['id'] for n in archived}
        assert all(n['status'] == 'archived' for n in archived)
        everything = run_tool('list_notifications', {'status': 'all', 'limit': 500}, instance)['notifications']
        assert {first, second, third} <= {n['id'] for n in everything}

        with pytest.raises(LookupError, match='2000000'):
            run_tool('update_notifications', {'action': 'ack', 'ids': [third, 2_000_000]}, instance)
    finally:
        left = [n['id'] for n in instance.notifications(9) if (n.get('content') or {}).get('data', '').startswith(word)]
        if left:
            instance.acknowledge_notifications(left, archive=True)
    assert {n['is_ack'] for n in instance.notifications(9) if (n.get('content') or {}).get('data', '')
            .startswith(word)} == {2}


def test_channel_subscription_roundtrip(instance):
    channel = next(c for c in instance.notification_channels() if c['subject'] == 'Synchronized Collection With Me')
    if channel['subscribed']:
        pytest.skip('the test user already subscribes to this channel; the test would have to leave it')
    subscribed = False
    try:
        out = run_tool('update_notifications', {'action': 'subscribe', 'channel_id': channel['id']}, instance)
        subscribed = True
        assert out == {'action': 'subscribe', 'channel_id': channel['id'], 'subscribed': True}
        again = next(c for c in run_tool('list_notifications', {}, instance)['channels'] if c['id'] == channel['id'])
        if again['subscribed'] is not None:  # ELN 4.0.2 cannot tell (its channels_user route fails)
            assert again['subscribed'] is True
        with pytest.raises(ChemotionServerError, match='already be subscribed'):  # the ELN refuses a duplicate
            run_tool('update_notifications', {'action': 'subscribe', 'channel_id': channel['id']}, instance)
        out = run_tool('update_notifications', {'action': 'unsubscribe', 'channel_id': channel['id']}, instance)
        subscribed = False
        assert out == {'action': 'unsubscribe', 'channel_id': channel['id'], 'subscribed': False}
        with pytest.raises(ChemotionServerError, match='not be subscribed'):
            run_tool('update_notifications', {'action': 'unsubscribe', 'channel_id': channel['id']}, instance)
    finally:
        if subscribed:
            instance.set_channel_subscription(channel['id'], False)
    after = next(c for c in instance.notification_channels() if c['id'] == channel['id'])
    assert after['subscribed'] in (False, None)


# ---- text templates

def test_personal_text_template_lifecycle(instance):
    word = _word()
    tt = instance.text_templates()
    try:
        added = run_tool('edit_text_template', {'action': 'add', 'name': word, 'text': 'first body'}, instance)
        assert added['name'] == word and added['text'] == 'first body' and added['ops'] == [{'insert': 'first body'}]
        listed = run_tool('list_text_templates', {'scope': 'personal'}, instance)
        assert listed.keys() == {'personal'} and added in listed['personal']
        assert run_tool('list_text_templates', {'scope': 'personal', 'name': word}, instance) == {'personal': [added]}
        assert run_tool('list_text_templates', {'scope': 'personal', 'name': word + 'x'}, instance) == {'personal': []}
        with pytest.raises(ValueError, match='already|Cannot create'):
            run_tool('edit_text_template', {'action': 'add', 'name': word, 'text': 'again'}, instance)

        ops = [{'insert': 'bold', 'attributes': {'bold': True}}, {'insert': ' tail\n'}]
        changed = run_tool('edit_text_template', {'action': 'change', 'id': added['id'], 'ops': ops}, instance)
        assert changed['ops'] == ops and changed['name'] == word and changed['text'] == 'bold tail\n'
        renamed = run_tool('edit_text_template', {'action': 'change', 'id': added['id'], 'name': word + 'r'},
                           instance)
        assert renamed['name'] == word + 'r' and renamed['ops'] == ops
        stored = next(t for t in tt.personal() if t.id == added['id'])
        assert (stored.name, stored.ops) == (word + 'r', ops)

        by_ops = run_tool('edit_text_template', {'action': 'add', 'name': word + 'o', 'ops': ops}, instance)
        assert by_ops['ops'] == ops and by_ops['id'] != added['id']

        with pytest.raises(InvalidArguments, match='confirm'):
            run_tool('edit_text_template', {'action': 'delete', 'id': added['id']}, instance)
        assert added['id'] in {t.id for t in tt.personal()}
        gone = run_tool('edit_text_template', {'action': 'delete', 'id': added['id'], 'confirm': True}, instance)
        assert gone == {'action': 'delete', 'id': added['id']}
        assert added['id'] not in {t.id for t in tt.personal()} and by_ops['id'] in {t.id for t in tt.personal()}
        with pytest.raises(LookupError):
            run_tool('edit_text_template', {'action': 'delete', 'id': added['id'], 'confirm': True}, instance)
    finally:
        for t in tt.personal():
            if t.name.startswith(word):
                tt.delete_personal(t)
    assert not [t for t in tt.personal() if t.name.startswith(word)]


def test_predefined_text_templates_are_listed_not_edited(instance):
    listed = run_tool('list_text_templates', {'scope': 'predefined'}, instance)
    assert listed.keys() == {'predefined'} and listed['predefined']['names'] == instance.text_templates().predefined_names()
    names = listed['predefined']['names']
    assert names
    full = run_tool('list_text_templates', {'scope': 'predefined', 'name': names[0]}, instance)['predefined']
    assert len(full) == 1 and full[0]['name'] == names[0] and isinstance(full[0]['ops'], list)
    assert run_tool('list_text_templates', {'scope': 'predefined', 'name': _word()}, instance) == {'predefined': []}
    both = run_tool('list_text_templates', {}, instance)
    assert both.keys() == {'personal', 'predefined'}
    json.dumps(both)
