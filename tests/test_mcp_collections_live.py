"""Live checks of the collection tools (M2.1): each snippet runs against the test ELN."""
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments


def _label() -> str:
    return 'API_TEST_' + uuid.uuid4().hex[:12]


@pytest.fixture()
def own(instance_with_collection):
    """The instance, the fixture's collection and a cleanup list of collections to delete afterwards."""
    instance = instance_with_collection['instance']
    created: list[int] = []
    yield instance, instance_with_collection['main_collection'], created
    root = instance.get_root_collection()
    for collection_id in created:
        for hit in root.find(id=collection_id)[:1]:
            hit.delete()
    root.save()


def _sample(collection, smiles='C'):
    sample = collection.new_sample_smiles(smiles)
    sample.save()
    return sample


def test_list_collections(own):
    instance, main, created = own
    child = run_tool('create_collection', {'label': _label(), 'parent': {'id': main.id}}, instance)
    created.append(child['id'])
    rows = run_tool('list_collections', {}, instance)
    by_id = {r['id']: r for r in rows}
    assert by_id[main.id]['path'] == main.get_path() and by_id[main.id]['depth'] == 1
    assert by_id[main.id]['shared_with_me'] is False
    assert by_id[child['id']]['depth'] == 2
    assert [r['id'] for r in rows].index(main.id) < [r['id'] for r in rows].index(child['id'])
    assert all(r['depth'] == 1 for r in run_tool('list_collections', {'max_depth': 1, 'include_shared': False}, instance))
    own_only = run_tool('list_collections', {'include_shared': False}, instance)
    assert not any(r['shared_with_me'] for r in own_only)
    assert isinstance(rows[0]['label'], str)


def test_get_collection_by_id_and_path_with_parts(own):
    instance, main, _ = own
    sample = _sample(main)
    parts = ['sharing', 'metadata', 'inventory', 'literature', 'counts']
    by_id = run_tool('get_collection', {'id': main.id, 'parts': parts}, instance)
    by_path = run_tool('get_collection', {'path': main.get_path()}, instance)
    assert by_id['id'] == main.id == by_path['id'] and by_id['label'] == main.label
    assert 'sharing' not in by_path and 'counts' not in by_path
    assert by_id['sharing'] == [] and by_id['metadata'] is None
    assert by_id['counts']['sample'] == 1 and by_id['counts']['reaction'] == 0
    assert set(by_id['literature']) == {'collection', 'sample', 'reaction', 'research_plan'}
    assert sample.id
    assert run_tool('get_collection', {'id': instance.get_root_collection().id}, instance)['label'] == 'All'
    with pytest.raises(InvalidArguments):
        run_tool('get_collection', {'id': main.id, 'path': main.get_path()}, instance)
    with pytest.raises(LookupError):
        run_tool('get_collection', {'id': 987654321}, instance)


def test_get_collection_graph(own):
    instance, main, _ = own
    sample = _sample(main)
    try:
        graph = run_tool('get_collection_graph', {'collection_id': main.id}, instance)
    except ConnectionError as error:  # the sample explorer is a switchable UI component
        assert 'sample explorer' in str(error)
        pytest.skip('the test ELN has the sample explorer switched off')
    assert [s['id'] for s in graph['samples']] == [sample.id]
    assert graph['reactions'] == [] and len(graph['molecules']) == 1
    assert set(graph['samples'][0]) >= {'id', 'ancestry', 'molecule_id', 'name', 'short_label', 'sample_svg_file'}


def test_create_collection_variants(own):
    instance, main, created = own
    top = run_tool('create_collection', {'label': _label()}, instance)
    created.append(top['id'])
    assert top['path'] == '/' + top['path'].split('/')[1] and top['id']
    inner = run_tool('create_collection', {'label': 'inner', 'parent': {'id': main.id}}, instance)
    created.append(inner['id'])
    assert inner['path'] == f'{main.get_path()}/inner'
    again = run_tool('create_collection', {'label': 'inner', 'parent': {'path': main.get_path()},
                                           'allow_existing': True}, instance)
    assert again == inner
    duplicate = run_tool('create_collection', {'label': 'inner', 'parent': {'id': main.id}}, instance)
    created.append(duplicate['id'])
    assert duplicate['id'] != inner['id']
    fresh = run_tool('create_collection', {'label': 'fresh', 'parent': {'path': main.get_path()},
                                           'allow_existing': True}, instance)
    created.append(fresh['id'])
    assert instance.get_collection_by_id(fresh['id']).label == 'fresh'
    with pytest.raises(InvalidArguments):
        run_tool('create_collection', {'label': 'a/b'}, instance)
    with pytest.raises(LookupError):
        run_tool('create_collection', {'label': 'x', 'parent': {'id': instance.get_root_collection().id}}, instance)


def test_update_collection_rename_move_place_metadata(own):
    instance, main, created = own
    a = run_tool('create_collection', {'label': 'a', 'parent': {'id': main.id}}, instance)
    b = run_tool('create_collection', {'label': 'b', 'parent': {'id': main.id}}, instance)
    c = run_tool('create_collection', {'label': 'c', 'parent': {'id': main.id}}, instance)
    created += [a['id'], b['id'], c['id']]

    renamed = run_tool('update_collection', {'id': a['id'], 'label': 'a2'}, instance)
    assert renamed['label'] == 'a2' and renamed['path'] == f'{main.get_path()}/a2'

    moved = run_tool('update_collection', {'id': c['id'], 'move_to': {'id': b['id']}}, instance)
    assert moved['path'] == f'{main.get_path()}/b/c'
    with pytest.raises(ValueError, match='into itself'):
        run_tool('update_collection', {'id': b['id'], 'move_to': {'id': c['id']}}, instance)

    placed = run_tool('update_collection', {'id': b['id'], 'position': 1}, instance)
    children = [x.id for x in instance.get_collection_by_id(main.id).children]
    assert children[0] == b['id'] and placed['position'] == 1
    assert children == sorted(children, key=lambda i: instance.get_collection_by_id(i).position)

    top = run_tool('update_collection', {'id': c['id'], 'move_to': None}, instance)
    assert top['path'] == f"/{top['label']}"

    meta = {'title': 'MCP metadata', 'description': 'written by test'}
    run_tool('update_collection', {'id': a['id'], 'metadata': meta}, instance)
    stored = run_tool('get_collection', {'id': a['id'], 'parts': ['metadata']}, instance)['metadata']
    assert stored['title'] == 'MCP metadata'

    with pytest.raises(InvalidArguments):
        run_tool('update_collection', {'id': a['id'], 'label': 'x', 'position': 2}, instance)
    with pytest.raises(LookupError, match='locked'):
        locked = next(r for r in run_tool('list_collections', {}, instance) if r['is_locked'])
        run_tool('update_collection', {'id': locked['id'], 'label': 'nope'}, instance)


def test_check_selection_rights(own):
    instance, main, _ = own
    sample, plate = _sample(main), main.new_wellplate()
    plate.save()
    rights = run_tool('check_selection_rights', {'collection_id': main.id, 'elements': [
        {'type': 'sample', 'id': sample.id}, {'type': 'wellplate', 'id': plate.id}]}, instance)
    assert rights == {'deletion_allowed': True, 'sharing_allowed': True, 'remove_allowed': True,
                      'update_allowed': True, 'is_top_secret': False}
    with pytest.raises(InvalidArguments):
        run_tool('check_selection_rights', {'collection_id': main.id, 'elements': []}, instance)


def test_add_elements_to_collection_and_organize(own):
    instance, main, created = own
    dest = run_tool('create_collection', {'label': 'dest', 'parent': {'id': main.id}}, instance)
    created.append(dest['id'])
    sample, plate = _sample(main), main.new_wellplate()
    plate.save()

    done = run_tool('add_elements_to_collection', {
        'destination_collection_id': dest['id'], 'source_collection_id': main.id,
        'elements': [{'type': 'sample', 'id': sample.id}, {'type': 'wellplate', 'id': plate.id}]}, instance)
    assert done['destination']['id'] == dest['id']
    assert [r['id'] for r in done['added']] == [sample.id, plate.id]
    target = instance.get_collection_by_id(dest['id'])
    assert [s.id for s in list.__iter__(target.get_samples(per_page=10))] == [sample.id]
    assert [w.id for w in list.__iter__(main.get_wellplates(per_page=10))] == [plate.id]  # still in the source

    # organize: add from 'All', then remove (needs confirm)
    other = _sample(main, 'N')
    added = run_tool('organize', {'action': 'add', 'collection_id': dest['id'], 'type': 'sample',
                                  'ids': [other.id]}, instance)
    assert added['action'] == 'add' and added['records'][0]['id'] == other.id
    assert len(target.get_samples(per_page=10)) == 2

    with pytest.raises(InvalidArguments, match='confirm'):
        run_tool('organize', {'action': 'remove', 'collection_id': dest['id'], 'type': 'sample', 'ids': [other.id]},
                 instance)
    removed = run_tool('organize', {'action': 'remove', 'collection_id': dest['id'], 'type': 'sample',
                                    'ids': [other.id], 'confirm': True}, instance)
    assert removed['removed'] == [other.id] and removed['locked_sample_ids'] == []
    assert [s.id for s in list.__iter__(instance.get_collection_by_id(dest['id']).get_samples(per_page=10))] == [sample.id]
    assert instance.get_sample(other.id).short_label  # not deleted: still in the source collection
    with pytest.raises(LookupError, match='All'):
        run_tool('organize', {'action': 'remove', 'collection_id': instance.get_root_collection().id,
                              'type': 'sample', 'ids': [other.id], 'confirm': True}, instance)


def test_organize_reports_locked_samples(own):
    instance, main, _ = own
    reaction = main.new_reaction()
    reaction.properties['starting_materials'].append(_sample(main))
    reaction.save()
    material = instance.get_reaction(reaction.id).properties['starting_materials'][0]
    result = run_tool('organize', {'action': 'remove', 'collection_id': main.id, 'type': 'sample',
                                   'ids': [material.id], 'confirm': True}, instance)
    # the ELN refuses to take a reaction's material out of the collection that holds the reaction
    assert result['locked_sample_ids'] == [material.id] and result['removed'] == []
    assert reaction.id in [r.id for r in list.__iter__(main.get_reactions(per_page=10))]
