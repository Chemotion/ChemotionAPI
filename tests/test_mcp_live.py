"""Live check of the MCP slice: a rendered snippet runs against the test ELN (M1.5, updated for M3.2)."""
from tests.mcp_helpers import run_snippet

from chemotion_api.mcp import catalog


def test_get_reaction_snippet_runs(instance_with_collection):
    instance = instance_with_collection['instance']
    reaction = instance_with_collection['main_collection'].new_reaction()
    reaction.save()

    source = catalog.call('get_reaction', {'id': reaction.id})
    result = run_snippet(source, instance)

    assert result['id'] == reaction.id
    assert result['type'] == 'reaction'
    assert result['products'] == []
