"""Live checks of the extended history and deletion tools (M8.3) against the test ELN.

Everything is created in collections labelled ``zz_m8_history_*``, which are deleted afterwards.
"""
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp import catalog


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


@pytest.fixture()
def col(logged_in_instance):
    instance = logged_in_instance
    label = 'zz_m8_history_' + uuid.uuid4().hex[:8]
    root = instance.get_root_collection()
    root.add_collection(label)
    root.save()
    yield instance, instance.get_root_collection().get_collection(label)
    root = instance.get_root_collection()
    for hit in root.find(label=label)[:1] if hasattr(root, 'find') else []:
        rest = [*hit.get_reactions(per_page=100), *hit.get_samples(per_page=100)]
        if rest:
            hit.delete_elements(*rest, delete_subsamples=True)
        hit.delete()
    root.save()


def _sample(c, name='one'):
    s = c.new_sample_smiles('CCO')
    s.properties['name'] = name
    s.save()
    return s


def test_record_history_list_and_revert(col):
    instance, c = col
    sample = _sample(c, 'first name')
    sample.properties['name'] = 'second name'
    sample.save()
    listing = run_tool('record_history', {'action': 'list', 'type': 'sample', 'id': sample.id}, instance)
    assert listing['total'] >= 2 and listing['versions'][0]['id'] > listing['versions'][-1]['id']
    changed = [f for v in listing['versions'] for ch in v['changes'] for f in ch['fields'] if f['name'] == 'name']
    assert changed and {'label', 'old_value', 'new_value', 'current_value', 'revertible'} <= set(changed[0])
    newest = next(v for v in listing['versions']
                  if any(f['name'] == 'name' and f['new_value'] == 'second name' for ch in v['changes'] for f in ch['fields']))
    assert len(run_tool('record_history', {'action': 'list', 'type': 'sample', 'id': sample.id, 'limit': 1}, instance)['versions']) == 1

    result = run_tool('record_history', {'action': 'revert', 'type': 'sample', 'id': sample.id,
                                         'version_id': newest['id'], 'fields': ['name'], 'confirm': True}, instance)
    assert result == {'type': 'sample', 'id': sample.id, 'version_id': newest['id'], 'fields': ['name']}
    assert instance.get_sample(sample.id).properties['name'] == 'first name'
    with pytest.raises(LookupError, match='no version 99999'):
        run_tool('record_history', {'action': 'revert', 'type': 'sample', 'id': sample.id, 'version_id': 99999,
                                    'confirm': True}, instance)


def test_delete_records(col):
    instance, c = col
    a, b = _sample(c, 'a'), _sample(c, 'b')
    result = run_tool('delete_records', {'collection_id': c.id, 'confirm': True,
                                         'records': [{'type': 'sample', 'id': a.id}]}, instance)
    assert result == {'collection_id': c.id, 'deleted': [{'type': 'sample', 'id': a.id}], 'kept': []}
    assert [s.id for s in c.get_samples(per_page=100)] == [b.id]


def test_delete_records_keeps_sample_of_reaction(col):
    instance, c = col
    reaction = c.new_reaction()
    reaction.starting_materials.append_no_split(c.new_sample_smiles('C'))
    reaction.save()
    material = instance.get_reaction(reaction.id).starting_materials[0]
    result = run_tool('delete_records', {'collection_id': c.id, 'confirm': True,
                                         'records': [{'type': 'sample', 'id': material.id}]}, instance)
    assert [r['id'] for r in result['kept']] == [material.id] and result['deleted'] == []


def test_delete_collection(col):
    instance, c = col
    child = run_tool('create_collection', {'label': 'inner', 'parent': {'id': c.id}}, instance)
    result = run_tool('delete_collection', {'id': c.id, 'confirm': True}, instance)
    assert result['id'] == c.id and result['label'] == c.label
    root = instance.get_root_collection()
    assert not root.find(id=c.id)
    assert [x.get_path() for x in root.find(id=child['id'])] == ['/inner']     # the child is kept, at the top
    run_tool('delete_collection', {'id': child['id'], 'confirm': True}, instance)
    assert not instance.get_root_collection().find(id=child['id'])
    with pytest.raises(LookupError):
        run_tool('delete_collection', {'id': c.id, 'confirm': True}, instance)
    with pytest.raises(LookupError, match='All'):
        run_tool('delete_collection', {'id': root.id, 'confirm': True}, instance)
