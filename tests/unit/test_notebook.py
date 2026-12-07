"""Notebook checks and the work digest (G15), offline: the listing is replaced by fake records."""
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from chemotion_api import notebook
from chemotion_api.notebook import ALL_CHECKS, CHECKS, check_entries, parse_eln_time, summarize_work

NOW = '07.12.2026, 10:00:00 +0000'
DELTA = {'ops': [{'insert': 'text\n'}]}
BLANK = {'ops': [{'insert': '\n'}]}


def _record(id_, kind, updated=NOW, created=NOW, n_analyses=0, **data):
    base = {'id': id_, 'short_label': f'{kind[0].upper()}-{id_}', 'updated_at': updated, 'created_at': created}
    return SimpleNamespace(id=id_, short_label=base['short_label'], json_data=base | data,
                           analyses=[object()] * n_analyses, load=lambda: None)


GOOD_REACTION = dict(status='Successful', description=DELTA, observation=BLANK, temperature={'userText': '20', 'data': []},
                     duration='2 h', products=[{'short_label': 'P1', 'real_amount_value': 0.5}])
GOOD_SAMPLE = dict(name='ethanol', external_label='', molecule={'cas': ['64-17-5']}, purity=0.99, xref={},
                   real_amount_value=1.0)


class _Fake:
    """Replaces ``notebook._listing``: records by type, honouring ``product_only``."""

    def __init__(self, **by_type):
        self.by_type, self.calls = by_type, []

    def __call__(self, collection, type_name, start, end, created=False, product_only=False, per_page=100):
        self.calls.append((type_name, start, end, created, product_only))
        records = self.by_type.get(type_name, [])
        if product_only:
            records = [r for r in records if r.id in self.by_type.get('product_ids', ())]
        yield from records


@pytest.fixture()
def instance():
    return SimpleNamespace(get_root_collection=lambda: 'ALL')


def _run(monkeypatch, instance, fake, **kw):
    monkeypatch.setattr(notebook, '_listing', fake)
    return check_entries(instance, **kw)


def _checks(findings):
    return sorted((f['type'], f['id'], f['check']) for f in findings)


def test_a_complete_record_has_no_findings(monkeypatch, instance):
    fake = _Fake(reaction=[_record(1, 'reaction', n_analyses=1, **GOOD_REACTION)],
                 sample=[_record(2, 'sample', n_analyses=1, **GOOD_SAMPLE)])
    found = _run(monkeypatch, instance, fake)
    assert list(found) == [] and found.checked == {'reaction': 1, 'sample': 1} and found.truncated is False


def test_every_reaction_check_fires_on_an_empty_reaction(monkeypatch, instance):
    empty = _record(1, 'reaction', status='', description=BLANK, observation=BLANK,
                    temperature={'userText': '', 'data': []}, duration='', products=[])
    found = _run(monkeypatch, instance, _Fake(reaction=[empty]), types=['reaction'])
    assert _checks(found) == [('reaction', 1, c) for c in sorted((
        'reaction_no_status', 'reaction_no_description', 'reaction_no_conditions', 'reaction_no_products',
        'reaction_no_analyses'))]
    assert found[0] == {'type': 'reaction', 'id': 1, 'short_label': 'R-1', 'check': 'reaction_no_status',
                        'message': 'The status is empty.'}


def test_successful_without_analyses_and_product_amounts(monkeypatch, instance):
    r = _record(1, 'reaction', **{**GOOD_REACTION, 'products': [{'short_label': 'P1', 'real_amount_value': 0},
                                                                  {'short_label': 'P2', 'real_amount_value': None},
                                                                  {'short_label': 'P3', 'real_amount_value': 2}]})
    found = _run(monkeypatch, instance, _Fake(reaction=[r]), types=['reaction'])
    assert _checks(found) == [('reaction', 1, 'reaction_no_analyses'), ('reaction', 1, 'reaction_product_no_amount'),
                              ('reaction', 1, 'reaction_product_no_amount'),
                              ('reaction', 1, 'reaction_successful_no_analyses')]
    assert [f['message'] for f in found if f['check'] == 'reaction_product_no_amount'] == [
        'Product P1 has no real amount.', 'Product P2 has no real amount.']


def test_a_temperature_or_a_duration_is_a_condition(monkeypatch, instance):
    only_temp = _record(1, 'reaction', **{**GOOD_REACTION, 'duration': '', 'temperature': {'userText': '', 'data': [1]}})
    only_dur = _record(2, 'reaction', **{**GOOD_REACTION, 'temperature': {'userText': ' ', 'data': []}})
    found = _run(monkeypatch, instance, _Fake(reaction=[only_temp, only_dur]), types=['reaction'],
                 checks=['reaction_no_conditions'])
    assert list(found) == []


def test_sample_checks(monkeypatch, instance):
    bare = _record(3, 'sample', name='', external_label=' ', molecule={'cas': []}, purity=None, xref={'cas': ''},
                   real_amount_value=0)
    fake = _Fake(sample=[bare, _record(4, 'sample', n_analyses=2, **GOOD_SAMPLE | {'real_amount_value': 0})],
                 product_ids={3, 4})
    found = _run(monkeypatch, instance, fake, types=['sample'])
    assert _checks(found) == sorted([
        ('sample', 3, 'sample_unnamed'), ('sample', 3, 'sample_no_cas'), ('sample', 3, 'sample_no_purity'),
        ('sample', 3, 'sample_no_analyses'), ('sample', 3, 'sample_product_no_real_amount'),
        ('sample', 4, 'sample_product_no_real_amount')])
    # a sample that is not a product is not asked for a real amount; the xref CAS counts
    plain = _record(5, 'sample', n_analyses=1, **GOOD_SAMPLE | {'real_amount_value': 0, 'molecule': {'cas': []},
                                                                  'xref': {'cas': '1-1-1'}})
    assert list(_run(monkeypatch, instance, _Fake(sample=[plain]), types=['sample'])) == []


def test_checks_select_what_runs(monkeypatch, instance):
    fake = _Fake(reaction=[_record(1, 'reaction', status='')], sample=[_record(2, 'sample', name='')])
    found = _run(monkeypatch, instance, fake, checks=['sample_unnamed'])
    assert _checks(found) == [('sample', 2, 'sample_unnamed')] and found.checked['reaction'] == 0
    assert [c[0] for c in fake.calls] == ['sample']      # nothing was listed for the type without a selected check
    assert set(ALL_CHECKS) == {c for g in CHECKS.values() for c in g}


def test_the_window_is_exact_and_limit_truncates(monkeypatch, instance):
    old = _record(1, 'reaction', updated='01.12.2026, 10:00:00 +0000', status='')
    inside = _record(2, 'reaction', updated='06.12.2026, 10:00:00 +0000', status='')
    edge = _record(3, 'reaction', updated='07.12.2026, 10:00:00 +0000', status='')
    late = _record(4, 'reaction', updated='08.12.2026, 10:00:00 +0000', status='')
    fake = _Fake(reaction=[late, edge, inside, old])
    found = _run(monkeypatch, instance, fake, types=['reaction'], checks=['reaction_no_status'],
                 updated_from='2026-12-02T00:00:00', updated_to='2026-12-07T10:00:00Z')
    assert [f['id'] for f in found] == [3, 2] and found.checked == {'reaction': 2}
    assert fake.calls[0][1:3] == (datetime(2026, 12, 2, tzinfo=UTC), datetime(2026, 12, 7, 10, tzinfo=UTC))
    limited = _run(monkeypatch, instance, _Fake(reaction=[late, edge, inside, old]), types=['reaction'],
                   checks=['reaction_no_status'], limit=2)
    assert [f['id'] for f in limited] == [4, 3] and limited.truncated is True and limited.checked == {'reaction': 2}


def test_bad_arguments(monkeypatch, instance):
    monkeypatch.setattr(notebook, '_listing', _Fake())
    for kw, msg in (({'types': ['wellplate']}, 'Cannot check'), ({'checks': ['nope']}, 'Unknown check'),
                    ({'limit': 0}, 'between 1 and 500'), ({'limit': 501}, 'between 1 and 500')):
        with pytest.raises(ValueError, match=msg):
            check_entries(instance, **kw)


def test_parse_eln_time():
    assert parse_eln_time('07.12.2026, 11:46:48 +0000') == datetime(2026, 12, 7, 11, 46, 48, tzinfo=UTC)
    assert parse_eln_time('07.12.2026, 13:46:48 +0200') == datetime(2026, 12, 7, 11, 46, 48, tzinfo=UTC)
    assert parse_eln_time('2026-12-07T11:46:48') == datetime(2026, 12, 7, 11, 46, 48, tzinfo=UTC)
    assert parse_eln_time('garbage') is None and parse_eln_time(None) is None


def _summary(monkeypatch, instance, fake, **kw):
    monkeypatch.setattr(notebook, '_listing', fake)
    return summarize_work(instance, **kw)


def test_summarize_work_counts_each_record_once(monkeypatch, instance):
    made = _record(1, 'sample', created='05.12.2026, 09:00:00 +0000', updated='06.12.2026, 09:00:00 +0000')
    changed = _record(2, 'sample', created='01.11.2026, 09:00:00 +0000', updated='05.12.2026, 12:00:00 +0000')
    ignored = _record(3, 'sample', created='01.11.2026, 09:00:00 +0000', updated='02.11.2026, 12:00:00 +0000')
    react = _record(4, 'reaction', created='06.12.2026, 09:00:00 +0000', updated='06.12.2026, 10:00:00 +0000',
                    status='Successful', name='rxn')
    fake = _Fake(sample=[made, changed, ignored], reaction=[react])
    out = _summary(monkeypatch, instance, fake, since='2026-12-04T00:00:00', until='2026-12-07T00:00:00')
    assert out['counts'] == {'sample': {'created': 1, 'updated': 1}, 'reaction': {'created': 1, 'updated': 0}}
    items = {(i['type'], i['id']): i for i in out['items']}
    assert set(items) == {('sample', 1), ('sample', 2), ('reaction', 4)}
    assert items[('reaction', 4)]['status'] == 'Successful' and items[('reaction', 4)]['name'] == 'rxn'
    assert items[('sample', 2)]['change'] == 'updated' and items[('sample', 1)]['change'] == 'created'
    ordered = [i['updated_at'] for i in out['items']]
    assert ordered == sorted(ordered, reverse=True)
    assert out['window'] == {'since': '2026-12-04T00:00:00+00:00', 'until': '2026-12-07T00:00:00+00:00'}
    assert out['truncated'] is False


def test_summarize_work_limits_items_but_not_counts(monkeypatch, instance):
    rows = [_record(i, 'sample', created=f'0{i}.12.2026, 09:00:00 +0000', updated=f'0{i}.12.2026, 09:00:00 +0000')
            for i in range(1, 5)]
    out = _summary(monkeypatch, instance, _Fake(sample=rows), since='2026-12-01', until='2026-12-31', limit=2,
                   types=['sample'])
    assert out['counts'] == {'sample': {'created': 4, 'updated': 0}} and len(out['items']) == 2
    assert out['truncated'] is True and [i['id'] for i in out['items']] == [4, 3]


def test_summarize_work_default_window_ends_now_and_validates(monkeypatch, instance):
    fake = _Fake()
    out = _summary(monkeypatch, instance, fake, since='2026-12-01')
    assert out['counts'] == {'sample': {'created': 0, 'updated': 0}, 'reaction': {'created': 0, 'updated': 0}}
    assert datetime.fromisoformat(out['window']['until']) > datetime(2026, 12, 7, tzinfo=UTC)
    assert [(c[0], c[3]) for c in fake.calls] == [('sample', True), ('sample', False), ('reaction', True), ('reaction', False)]
    monkeypatch.setattr(notebook, '_listing', _Fake())
    with pytest.raises(ValueError, match='end after'):
        summarize_work(instance, since='2026-12-05', until='2026-12-01')
    with pytest.raises(ValueError, match='Cannot summarise'):
        summarize_work(instance, since='2026-12-05', types=['vessel'])


def test_element_set_filters_on_the_creation_time_when_asked(monkeypatch):
    from chemotion_api.elements import ElementSet
    sent = []

    class Server:
        def get(self, url, data=None, **kw):
            sent.append(dict(data))
            return SimpleNamespace(status_code=200, headers={'X-Total-Pages': '1', 'X-Total': '0'},
                                   json=lambda: {'samples': []})

    monkeypatch.setattr('chemotion_api.elements.GenericSegments', lambda session: SimpleNamespace(all_classes=[]))
    records = ElementSet(Server(), {'name': 'sample', 'is_generic': False, 'label': 'Sample'}, 7)
    records.load_elements(10, None, datetime(2026, 12, 1, tzinfo=UTC))
    records.load_elements(10, None, datetime(2026, 12, 1, tzinfo=UTC), filter_created_at=True)
    assert [d['filter_created_at'] for d in sent] == [False, True]
    assert sent[1]['from_date'] == int(datetime(2026, 12, 1, tzinfo=UTC).timestamp())
    records.page = 1  # a later page keeps the option
    assert sent[-1]['filter_created_at'] is True


def test_a_date_only_end_bound_includes_that_whole_day(monkeypatch, instance):
    late_on_the_day = _record(1, 'sample', created='07.12.2026, 18:00:00 +0000', updated='07.12.2026, 18:00:00 +0000')
    out = _summary(monkeypatch, instance, _Fake(sample=[late_on_the_day]), since='2026-12-01', until='2026-12-07')
    assert out['counts']['sample'] == {'created': 1, 'updated': 0}
