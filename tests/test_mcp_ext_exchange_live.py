"""Live checks of the extended exchange tools (M8.3) against the test ELN.

Everything is created in collections labelled ``zz_m8_exchange_*``, which are deleted afterwards.
"""
import uuid

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp import catalog

SDF = """ethanol
  test

  3  2  0  0  0  0  0  0  0  0999 V2000
    0.0000    0.0000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    1.2000    0.7000    0.0000 C   0  0  0  0  0  0  0  0  0  0  0  0
    2.4000    0.0000    0.0000 O   0  0  0  0  0  0  0  0  0  0  0  0
  1  2  1  0  0  0  0
  2  3  1  0  0  0  0
M  END
$$$$
"""


@pytest.fixture(autouse=True)
def extended():
    catalog.set_extended(True)
    yield
    catalog.set_extended(False)


@pytest.fixture()
def col(logged_in_instance):
    instance = logged_in_instance
    label = 'zz_m8_exchange_' + uuid.uuid4().hex[:8]
    root = instance.get_root_collection()
    root.add_collection(label)
    root.save()
    yield instance, instance.get_root_collection().get_collection(label)
    root = instance.get_root_collection()
    for collection in root.find(label=label):
        rest = [*collection.get_reactions(per_page=100), *collection.get_samples(per_page=100),
                *collection.get_research_plans(per_page=100)]
        if rest:
            collection.delete_elements(*rest, delete_subsamples=True)
        collection.delete()
    root.save()


def _sample(c, smiles='CCO', name='s'):
    s = c.new_sample_smiles(smiles)
    s.properties['name'] = name
    s.save()
    return s


def test_import_samples(col, tmp_path):
    instance, c = col
    path = tmp_path / 'one.sdf'
    path.write_text(SDF)
    result = run_tool('import_samples', {'collection_id': c.id, 'path': str(path), 'timeout': 120}, instance)
    assert result['ok'] is True and result['level'] == 'success'
    assert len(list(c.get_samples(per_page=100))) == 1
    with pytest.raises(ValueError, match='Cannot import'):
        run_tool('import_samples', {'collection_id': c.id, 'path': str(tmp_path / 'x.txt')}, instance)


def test_export_records(col, tmp_path):
    instance, c = col
    sample = _sample(c)
    target = tmp_path / 'out.xlsx'
    result = run_tool('export_records', {'action': 'elements', 'collection_id': c.id, 'path': str(target),
                                         'records': [{'type': 'sample', 'id': sample.id}]}, instance)
    assert result['path'] == str(target) and result['bytes'] > 0 and target.stat().st_size == result['bytes']
    with pytest.raises(FileExistsError):
        run_tool('export_records', {'action': 'elements', 'collection_id': c.id, 'path': str(target),
                                    'records': [{'type': 'sample', 'id': sample.id}]}, instance)
    again = run_tool('export_records', {'action': 'elements', 'collection_id': c.id, 'path': str(target), 'file_format': 'sdf',
                                        'overwrite': True, 'confirm': True,
                                        'records': [{'type': 'sample', 'id': sample.id}]}, instance)
    assert again['bytes'] > 0 and b'$$$$' in target.read_bytes()

    reaction = c.new_reaction()
    reaction.starting_materials.append_no_split(c.new_sample_smiles('CCO'))
    reaction.products.append_no_split(c.new_sample_smiles('CC=O'))
    reaction.save()
    smiles_file = tmp_path / 'r.txt'
    result = run_tool('export_records', {'action': 'reaction_smiles', 'collection_id': c.id, 'path': str(smiles_file),
                                         'records': [{'type': 'reaction', 'id': reaction.id}]}, instance)
    assert result['bytes'] > 0 and '>' in smiles_file.read_text()
    with pytest.raises(ValueError, match='Only reactions'):
        run_tool('export_records', {'action': 'reaction_smiles', 'collection_id': c.id, 'path': str(tmp_path / 'z.txt'),
                                    'records': [{'type': 'sample', 'id': sample.id}]}, instance)


def test_get_structure_image(col, tmp_path):
    instance, c = col
    sample = _sample(c)
    svg = run_tool('get_structure_image', {'kind': 'sample', 'id': sample.id}, instance)['svg']
    assert '<svg' in svg
    reaction = c.new_reaction()
    reaction.starting_materials.append_no_split(c.new_sample_smiles('CCO'))
    reaction.products.append_no_split(c.new_sample_smiles('CC=O'))
    reaction.save()
    scheme = run_tool('get_structure_image', {'kind': 'reaction_scheme', 'id': reaction.id}, instance)['svg']
    assert '<svg' in scheme
    path = tmp_path / 'r.svg'
    written = run_tool('get_structure_image', {'kind': 'reaction_scheme', 'id': reaction.id, 'path': str(path),
                                               'products_only': True}, instance)
    assert written['path'] == str(path) and path.read_text().lstrip().startswith(('<?xml', '<svg'))
    with pytest.raises(FileExistsError):
        run_tool('get_structure_image', {'kind': 'reaction_scheme', 'id': reaction.id, 'path': str(path)}, instance)


def test_download_file(col, tmp_path):
    instance, c = col
    plan = c.new_research_plan()
    plan.name = 'zz m8 plan'
    plan.save()
    source = tmp_path / 'note m8.txt'
    source.write_text('hello m8')
    plan.attachments.add_file(str(source))
    plan.save()
    sample = instance.get_research_plan(plan.id)
    attachment_id = sample.attachments[0]['id']
    out = tmp_path / 'out'
    out.mkdir()
    result = run_tool('download_file', {'type': 'research_plan', 'id': sample.id, 'attachment_id': attachment_id,
                                        'directory': str(out)}, instance)
    assert result['filename'] == 'note m8.txt' and result['bytes'] == 8
    assert (out / 'note m8.txt').read_text() == 'hello m8'
    with pytest.raises(FileExistsError):
        run_tool('download_file', {'type': 'research_plan', 'id': sample.id, 'attachment_id': attachment_id,
                                   'directory': str(out)}, instance)
    run_tool('download_file', {'type': 'research_plan', 'id': sample.id, 'attachment_id': attachment_id,
                               'directory': str(out), 'overwrite': True, 'confirm': True}, instance)
    with pytest.raises(LookupError, match='has no file'):
        run_tool('download_file', {'type': 'research_plan', 'id': sample.id, 'attachment_id': 987654321,
                                   'directory': str(out)}, instance)
    with pytest.raises(NotADirectoryError):
        run_tool('download_file', {'type': 'research_plan', 'id': sample.id, 'attachment_id': attachment_id,
                                   'directory': str(out / 'missing')}, instance)


def test_transfer_collection_zip_round_trip(col, tmp_path):
    instance, c = col
    _sample(c, 'CCO', 'zipped')
    archive = tmp_path / 'c.zip'
    result = run_tool('transfer_collection_zip', {'action': 'export', 'collection_id': c.id, 'path': str(archive),
                                                  'timeout': 300}, instance)
    assert result['bytes'] > 0 and archive.exists()
    with pytest.raises(FileExistsError):
        run_tool('transfer_collection_zip', {'action': 'export', 'collection_id': c.id, 'path': str(archive)}, instance)
    created = run_tool('transfer_collection_zip', {'action': 'import', 'path': str(archive)}, instance)
    try:
        assert created and all(row['id'] and row['path'] for row in created)
    finally:
        root = instance.get_root_collection()
        for row in created:
            for hit in root.find(id=row['id']):
                rest = list(hit.get_samples(per_page=100))
                if rest:
                    hit.delete_elements(*rest)
                hit.delete()
        root.save()


def test_share_collection(col):
    instance, c = col
    assert run_tool('share_collection', {'action': 'list', 'collection_id': c.id}, instance) == []
    matches = [u for u in instance.find_user_by_name('Max Mustermann') if u.name_abbreviation == 'MM']
    if not matches:
        pytest.skip('the test ELN has no second user "Max Mustermann" (MM) to share with')
    shared = run_tool('share_collection', {'action': 'share', 'collection_id': c.id, 'permission': 'ReadElements',
                                           'detail_level': 3, 'targets': [{'person': 'Max Mustermann'}]}, instance)
    assert len(shared) == 1 and shared[0]['shared_with_id'] == matches[0].id and shared[0]['permission_level'] == 0
    updated = run_tool('share_collection', {'action': 'update', 'collection_id': c.id, 'share_id': shared[0]['id'],
                                            'permission': 'EditElements', 'detail_level': 5}, instance)
    assert updated[0]['permission_level'] == 1 and updated[0]['sample_detail_level'] == 5
    with pytest.raises(LookupError, match='matches 0 people'):
        run_tool('share_collection', {'action': 'unshare', 'collection_id': c.id, 'confirm': True,
                                      'targets': [{'person': 'Nobody At All'}]}, instance)
    revoked = run_tool('share_collection', {'action': 'unshare', 'collection_id': c.id, 'confirm': True, 'all': True}, instance)
    assert revoked['removed'] == 1 and revoked['shares'] == []
    with pytest.raises(LookupError):
        run_tool('share_collection', {'action': 'share', 'collection_id': c.id, 'permission': 'ReadElements',
                                      'detail_level': 3, 'targets': [{'group_id': 987654321}]}, instance)
