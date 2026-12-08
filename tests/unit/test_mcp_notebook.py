"""Offline tests of the notebook tools (M4.4): rendering, schemas and the result helper."""
import pytest
from _mcp_tool_checks import HOSTILE, check_hostile, check_invalid, check_module, check_renders

from chemotion_api.mcp import catalog
from chemotion_api.mcp.data import notebook as data
from chemotion_api.mcp.tools.notebook import TOOLS
from chemotion_api.notebook import ALL_CHECKS, Findings

ALL_VALID = [
    ('check_entries', {}),
    ('check_entries', {'collection_id': 5, 'types': ['sample'], 'checks': ['sample_no_cas', 'sample_no_purity'],
                       'updated_from': '2026-12-01T00:00:00Z', 'updated_to': '2026-12-07T00:00:00+01:00', 'limit': 500}),
    *[('check_entries', {'checks': [c]}) for c in ALL_CHECKS],
    ('summarize_work', {'since': '2026-12-01T00:00:00Z'}),
    ('summarize_work', {'since': '2026-12-01T00:00:00Z', 'until': '2026-12-07T00:00:00Z', 'collection_id': 3,
                        'types': ['reaction', 'wellplate', 'screen', 'research_plan'], 'limit': 10}),
]

INVALID = [
    ('check_entries', {'types': []}),
    ('check_entries', {'types': ['wellplate']}),
    ('check_entries', {'types': ['sample', 'sample']}),
    ('check_entries', {'checks': ['everything']}),
    ('check_entries', {'checks': []}),
    ('check_entries', {'limit': 0}),
    ('check_entries', {'limit': 501}),
    ('check_entries', {'collection_id': 0}),
    ('check_entries', {'updated_from': 'yesterday'}),
    ('check_entries', {'fix': True}),
    ('summarize_work', {}),
    ('summarize_work', {'since': 'last week'}),
    ('summarize_work', {'since': '2026-12-01T00:00:00Z', 'types': ['vessel']}),
    ('summarize_work', {'since': '2026-12-01T00:00:00Z', 'types': []}),
    ('summarize_work', {'since': '2026-12-01T00:00:00Z', 'limit': 501}),
]

HOSTILE_ARGS = [
    ('check_entries', {'updated_from': HOSTILE, 'updated_to': HOSTILE, 'checks': [HOSTILE]}),
    ('summarize_work', {'since': HOSTILE, 'until': HOSTILE}),
]


def test_module():
    check_module(TOOLS, {'check_entries': 'read', 'summarize_work': 'read'}, 'M4.4')


def test_descriptions_document_rules_fields_and_window():
    text = {t.name: t.description for t in TOOLS}
    for check in ALL_CHECKS:
        assert check in text['check_entries']
    for phrase in ('without a zone are UTC', 'updated_at', 'limit', 'without changing anything', 'findings'):
        assert phrase in text['check_entries']
    for phrase in ('without a zone are UTC', 'exact to the second', 'created', 'updated', 'counts', 'items'):
        assert phrase in text['summarize_work']


@pytest.mark.parametrize('name, args', ALL_VALID)
def test_valid_arguments_render(name, args):
    check_renders(name, args)


@pytest.mark.parametrize('name, args', INVALID)
def test_invalid_arguments(name, args):
    check_invalid(name, args)


@pytest.mark.parametrize('name, args', HOSTILE_ARGS)
def test_hostile(name, args):
    check_hostile(name, args)


def test_snippets_read_as_described():
    assert catalog.call('check_entries', {}).splitlines()[1:] == [
        'from chemotion_api.mcp.data import notebook', 'findings = instance.check_entries(None, limit=200)',
        'result = notebook.report(findings)']
    assert "instance.check_entries(5, types=['reaction'], checks=['reaction_no_status'], " \
           "updated_from='2026-12-01T00:00:00Z', limit=7)" in catalog.call(
        'check_entries', {'collection_id': 5, 'types': ['reaction'], 'checks': ['reaction_no_status'],
                          'updated_from': '2026-12-01T00:00:00Z', 'limit': 7})
    assert catalog.call('summarize_work', {'since': '2026-12-01T00:00:00Z', 'collection_id': 3}).splitlines()[1:] == [
        "result = instance.summarize_work('2026-12-01T00:00:00Z', collection=3, limit=200)"]


def test_report_is_plain_data():
    found = Findings()
    found.checked = {'sample': 2}
    found.append({'type': 'sample', 'id': 1, 'short_label': 'S-1', 'check': 'sample_no_cas', 'message': 'm'})
    assert data.report(found) == {'checked': {'sample': 2}, 'truncated': False, 'count': 1,
                                  'findings': [{'type': 'sample', 'id': 1, 'short_label': 'S-1',
                                                'check': 'sample_no_cas', 'message': 'm'}]}
