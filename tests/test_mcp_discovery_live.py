"""Live checks of the operation discovery tools (M6): the delegated snippets run like the specific tools'."""
import uuid

from tests.mcp_helpers import run_snippet, run_tool

from chemotion_api.mcp import catalog


def test_find_operation_snippet_runs(logged_in_instance):
    result = run_tool('find_operation', {'query': 'what collections do I have', 'limit': 3}, logged_in_instance)
    assert 'list_collections' in [m['name'] for m in result]


def test_run_read_operation_equals_the_specific_tool(instance_with_collection):
    instance = instance_with_collection['instance']
    main = instance_with_collection['main_collection']
    delegated = catalog.call('run_read_operation', {'operation': 'list_collections', 'arguments': {}})
    assert delegated == catalog.call('list_collections', {})
    rows = run_snippet(delegated, instance)
    assert rows == run_tool('list_collections', {}, instance)
    assert main.id in [r['id'] for r in rows]


def test_run_write_operation_equals_the_specific_tool(instance_with_collection):
    instance = instance_with_collection['instance']
    main = instance_with_collection['main_collection']
    label = 'API_TEST_' + uuid.uuid4().hex[:12]
    args = {'label': label, 'parent': {'id': main.id}}
    delegated = catalog.call('run_write_operation', {'operation': 'create_collection', 'arguments': args})
    assert delegated == catalog.call('create_collection', args)
    result = run_snippet(delegated, instance)
    root = instance.get_root_collection()
    try:
        hits = root.find(id=result['id'])
        assert len(hits) == 1 and hits[0].label == label
        assert hits[0].get_path() == main.get_path() + '/' + label
    finally:
        for hit in root.find(id=result['id'])[:1]:
            hit.delete()
        root.save()
