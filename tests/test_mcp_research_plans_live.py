"""Live tests of the research plan tools (M3.3) against the test ELN."""
import base64
import json

from tests.mcp_helpers import run_tool

from chemotion_api.elements import research_plan as rp

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')


def _create(ic, body, name='plan'):
    return run_tool('create_research_plan', {'collection_id': ic['main_collection'].id, 'name': name, 'body': body},
                    ic['instance'])


def test_create_and_get_research_plan(instance_with_collection, tmp_path):
    ic = instance_with_collection
    instance = ic['instance']
    sample = ic['main_collection'].new_sample_smiles('CCO')
    sample.save()
    reaction = ic['main_collection'].new_reaction()
    reaction.save()
    image = tmp_path / 'pic.png'
    image.write_bytes(PNG)
    made = _create(ic, [
        {'type': 'richtext', 'text': 'Intro'},
        {'type': 'table', 'columns': ['Name', 'Age'], 'rows': [['X', 3], ['Y', 4]]},
        {'type': 'sample', 'sample_id': sample.id},
        {'type': 'reaction', 'reaction_id': reaction.id},
        {'type': 'image', 'path': str(image)}], name='my plan')
    assert made['name'] == 'my plan' and made['entries'] == 5
    got = run_tool('get_research_plan', {'id': made['id']}, instance)
    json.dumps(got)
    assert got['id'] == made['id'] and got['name'] == 'my plan' and got['short_label'] == made['short_label']
    kinds = [e['type'] for e in got['body']]
    assert kinds == ['richtext', 'table', 'sample', 'reaction', 'image']
    assert got['body'][0]['text'] == 'Intro'
    table = got['body'][1]
    assert [c['label'] for c in table['columns']] == ['Name', 'Age']
    assert table['rows'][1] == {table['columns'][0]['id']: 'Y', table['columns'][1]['id']: 4}
    assert got['body'][2]['sample']['id'] == sample.id and got['body'][3]['reaction']['id'] == reaction.id
    assert got['body'][4]['file_name'] == 'pic.png'


def test_edit_research_plan_body_steps(instance_with_collection, tmp_path):
    ic = instance_with_collection
    instance = ic['instance']
    sample = ic['main_collection'].new_sample_smiles('CC')
    sample.save()
    made = _create(ic, [{'type': 'richtext', 'text': 'one'}, {'type': 'table', 'columns': ['A'], 'rows': [['x']]}])
    pid = made['id']

    def edit(step):
        return run_tool('edit_research_plan_body', {'id': pid, 'step': step}, instance)

    def body():
        return run_tool('get_research_plan', {'id': pid}, instance)['body']

    edit({'op': 'add_entry', 'entry': {'type': 'richtext', 'text': 'zero'}, 'at_idx': 0})
    assert [e.get('text') for e in body() if e['type'] == 'richtext'] == ['zero', 'one']
    edit({'op': 'set_text', 'index': 1, 'text': 'ONE'})
    edit({'op': 'add_entry', 'entry': {'type': 'sample', 'sample_id': sample.id}})
    edit({'op': 'move', 'from_index': 3, 'to_index': 0})
    b = body()
    assert [e['type'] for e in b] == ['sample', 'richtext', 'richtext', 'table'] and b[2]['text'] == 'ONE'
    assert b[0]['sample']['id'] == sample.id
    edit({'op': 'table_add_columns', 'index': 3, 'labels': ['B']})
    edit({'op': 'table_add_row', 'index': 3, 'values': ['y', 'z']})
    edit({'op': 'table_set_entry', 'index': 3, 'row': 0, 'column': 'B', 'value': 'set'})
    t = body()[3]
    a_id, b_id = (c['id'] for c in t['columns'])
    assert t['rows'] == [{a_id: 'x', b_id: 'set'}, {a_id: 'y', b_id: 'z'}]
    edit({'op': 'table_remove_row', 'index': 3, 'row': 0})
    edit({'op': 'table_remove_column', 'index': 3, 'column': 'A'})
    t = body()[3]
    assert [c['label'] for c in t['columns']] == ['B'] and t['rows'] == [{b_id: 'z'}]
    edit({'op': 'remove', 'index': 0})
    assert [e['type'] for e in body()] == ['richtext', 'richtext', 'table']
    image = tmp_path / 'p.png'
    image.write_bytes(PNG)
    edit({'op': 'add_entry', 'entry': {'type': 'image', 'path': str(image)}, 'at_idx': 1})
    assert body()[1]['type'] == 'image'


def test_list_table_layouts(instance_with_collection):
    ic = instance_with_collection
    instance = ic['instance']
    saved = rp.save_table_schema(instance._con, 'mcp-m3-layout', {'columns': [{'headerName': 'A', 'field': 'a',
                                                                              'colId': 'a'}], 'rows': []})
    try:
        layouts = run_tool('list_table_layouts', {}, instance)
        mine = [x for x in layouts if x['name'] == 'mcp-m3-layout']
        assert len(mine) == 1 and mine[0]['value']['columns'][0]['headerName'] == 'A'
    finally:
        rp.delete_table_schema(instance._con, saved.get('id') or [x for x in instance.research_plan_table_schemas()
                                                                  if x['name'] == 'mcp-m3-layout'][0]['id'])
    assert not [x for x in run_tool('list_table_layouts', {}, instance) if x['name'] == 'mcp-m3-layout']
