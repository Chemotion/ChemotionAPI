"""Live checks of the notebook tools (M4.4): each snippet runs against the test ELN."""
import time
from datetime import UTC, datetime, timedelta

import pytest
from tests.mcp_helpers import run_tool

from chemotion_api.mcp.catalog import InvalidArguments
from chemotion_api.utils import text_to_quill


@pytest.fixture()
def ctx(instance_with_collection):
    return instance_with_collection['instance'], instance_with_collection['main_collection']


def _analysed(instance, kind, record):
    """Give a saved record one analysis."""
    fresh = getattr(instance, f'get_{kind}')(record.id)
    fresh.analyses.add_analyses('NMR')
    fresh.save_analyses()


def _full_reaction(instance, main):
    product = main.new_sample_smiles('CCO')
    reaction = main.new_reaction()
    reaction.properties['status'] = 'Successful'
    reaction.properties['description'] = text_to_quill('stirred')
    reaction.properties['duration'] = '2 h'
    reaction.properties['temperature']['userText'] = '25'
    reaction.properties['products'].append_no_split(product)
    reaction.save()
    reaction = instance.get_reaction(reaction.id)  # the amount of a product is set once the reaction exists
    reaction.properties['products'][0].properties['real_amount']['value'] = 1.5
    reaction.save()
    _analysed(instance, 'reaction', reaction)
    return reaction


def _by_record(result):
    out = {}
    for f in result['findings']:
        out.setdefault((f['type'], f['id']), set()).add(f['check'])
    return out


def _iso(delta=0):
    return (datetime.now(UTC) + timedelta(seconds=delta)).strftime('%Y-%m-%dT%H:%M:%S+00:00')


def test_check_entries_reports_gaps_and_leaves_complete_records_alone(ctx):
    instance, main = ctx
    bare_reaction = main.new_reaction()
    bare_reaction.save()
    full = _full_reaction(instance, main)
    bare = main.new_sample_smiles('C')
    bare.properties['purity'] = None
    bare.save()
    named = main.new_sample_smiles('CC')
    named.properties['name'] = 'ethane'
    named.save()
    _analysed(instance, 'sample', named)

    result = run_tool('check_entries', {'collection_id': main.id}, instance)
    found = _by_record(result)
    assert found[('reaction', bare_reaction.id)] == {
        'reaction_no_status', 'reaction_no_description', 'reaction_no_conditions', 'reaction_no_products',
        'reaction_no_analyses'}
    assert ('reaction', full.id) not in found, found.get(('reaction', full.id))
    assert {'sample_unnamed', 'sample_no_cas', 'sample_no_analyses'} <= found[('sample', bare.id)]
    # the CAS number comes from the server's lookup, which this stack may not do; everything else is complete
    assert found.get(('sample', named.id), set()) <= {'sample_no_cas'}
    assert result['count'] == len(result['findings']) and result['truncated'] is False
    assert result['checked']['reaction'] == 2 and result['checked']['sample'] >= 2
    one = next(f for f in result['findings'] if f['id'] == bare_reaction.id and f['check'] == 'reaction_no_status')
    assert set(one) == {'type', 'id', 'short_label', 'check', 'message'} and one['short_label']

    # selection of types and checks
    only = run_tool('check_entries', {'collection_id': main.id, 'types': ['reaction'],
                                      'checks': ['reaction_no_status', 'sample_no_cas']}, instance)
    assert _by_record(only) == {('reaction', bare_reaction.id): {'reaction_no_status'}}
    assert only['checked'] == {'reaction': 2}

    # nothing was changed
    assert instance.get_reaction(bare_reaction.id).properties['status'] in ('', None)


def test_a_failed_product_amount_check_names_the_product(ctx):
    instance, main = ctx
    product = main.new_sample_smiles('CCO')
    reaction = main.new_reaction()
    reaction.properties['status'] = 'Planned'
    reaction.properties['products'].append_no_split(product)
    reaction.save()
    out = run_tool('check_entries', {'collection_id': main.id, 'types': ['reaction'],
                                     'checks': ['reaction_product_no_amount', 'reaction_no_products']}, instance)
    assert [f['check'] for f in out['findings']] == ['reaction_product_no_amount'] and out['findings'][0]['id'] == reaction.id
    assert 'has no real amount' in out['findings'][0]['message']


def test_check_entries_window_and_limit(ctx):
    instance, main = ctx
    for _ in range(3):
        record = main.new_reaction()
        record.save()
    base = {'collection_id': main.id, 'types': ['reaction'], 'checks': ['reaction_no_status']}
    assert len(run_tool('check_entries', base, instance)['findings']) == 3
    assert run_tool('check_entries', base | {'updated_from': _iso(3600)}, instance)['findings'] == []
    assert run_tool('check_entries', base | {'updated_to': _iso(-3600)}, instance)['findings'] == []
    assert len(run_tool('check_entries', base | {'updated_from': _iso(-3600), 'updated_to': _iso(3600)},
                        instance)['findings']) == 3
    limited = run_tool('check_entries', base | {'limit': 2}, instance)
    assert limited['truncated'] is True and limited['checked']['reaction'] == 2 and len(limited['findings']) == 2
    with pytest.raises(InvalidArguments):
        run_tool('check_entries', base | {'limit': 501}, instance)
    with pytest.raises(LookupError):
        run_tool('check_entries', base | {'collection_id': 999999999}, instance)


def test_summarize_work(ctx):
    instance, main = ctx
    old = main.new_reaction()
    old.save()
    time.sleep(2)
    since = _iso()
    time.sleep(1)
    old = instance.get_reaction(old.id)
    old.properties['name'] = 'touched'
    old.properties['status'] = 'Planned'
    old.save()
    fresh_sample = main.new_sample_smiles('CCO')
    fresh_sample.properties['name'] = 'new one'
    fresh_sample.save()

    out = run_tool('summarize_work', {'since': since, 'collection_id': main.id}, instance)
    assert out['window']['since'].startswith(since[:19]) and out['truncated'] is False
    assert out['counts'] == {'sample': {'created': 1, 'updated': 0}, 'reaction': {'created': 0, 'updated': 1}}
    items = {(i['type'], i['id']): i for i in out['items']}
    assert set(items) == {('sample', fresh_sample.id), ('reaction', old.id)}
    assert items[('reaction', old.id)]['change'] == 'updated' and items[('reaction', old.id)]['status'] == 'Planned'
    assert items[('reaction', old.id)]['name'] == 'touched'
    assert items[('sample', fresh_sample.id)]['change'] == 'created' and items[('sample', fresh_sample.id)]['name'] == 'new one'
    assert items[('sample', fresh_sample.id)]['created_at'] <= items[('sample', fresh_sample.id)]['updated_at']
    # types and window
    reactions = run_tool('summarize_work', {'since': since, 'collection_id': main.id, 'types': ['reaction']}, instance)
    assert list(reactions['counts']) == ['reaction'] and [i['id'] for i in reactions['items']] == [old.id]
    assert run_tool('summarize_work', {'since': _iso(3600), 'until': _iso(7200), 'collection_id': main.id},
                    instance)['items'] == []
    with pytest.raises(ValueError, match='end after'):
        run_tool('summarize_work', {'since': _iso(3600), 'collection_id': main.id}, instance)
    wide = run_tool('summarize_work', {'since': _iso(-3600), 'collection_id': main.id}, instance)
    assert wide['counts'] == {'sample': {'created': 1, 'updated': 0}, 'reaction': {'created': 1, 'updated': 0}}
    capped = run_tool('summarize_work', {'since': _iso(-3600), 'collection_id': main.id, 'limit': 1}, instance)
    assert len(capped['items']) == 1 and capped['truncated'] is True and capped['counts'] == wide['counts']
    # every listed type works
    every = run_tool('summarize_work', {'since': _iso(-3600), 'collection_id': main.id,
                                        'types': ['sample', 'reaction', 'wellplate', 'screen', 'research_plan']}, instance)
    assert every['counts']['wellplate'] == {'created': 0, 'updated': 0}


def test_summarize_work_sees_wellplates_and_whole_instance(ctx):
    instance, main = ctx
    plate = main.new_wellplate()
    plate.save()
    out = run_tool('summarize_work', {'since': _iso(-3600), 'types': ['wellplate']}, instance)  # all collections
    assert plate.id in [i['id'] for i in out['items']] and out['counts']['wellplate']['created'] >= 1
