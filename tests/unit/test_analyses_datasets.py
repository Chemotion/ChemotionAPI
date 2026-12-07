"""Deleting a dataset (G12) and reading spectrum information (G13), offline."""
import json

import pytest

from chemotion_api.elements.abstract_element import AbstractElement, Analyses


def _dataset(ds_id, name, files=()):
    return {'id': ds_id, 'name': name, 'description': 'd', 'container_type': 'dataset', 'extended_metadata': {},
            'dataset': None, 'attachments': [{'id': i, 'filename': n, 'aasm_state': 'idle', 'content_type': 'x',
                                              'filesize': 4, 'thumb': False} for i, n in files]}


def _analysis(aid, name, datasets):
    return {'id': aid, 'name': name, 'description': '', 'container_type': 'analysis',
            'extended_metadata': {'kind': '1H', 'status': 'ok', 'content': {'ops': [{'insert': 'peak list\n'}]}},
            'children': datasets}


CONTAINER = {'id': 1, 'container_type': 'root', 'children': [{'id': 2, 'container_type': 'analyses', 'children': [
    _analysis(10, 'NMR', [_dataset(20, 'a.jdx', [(1, 'a.jdx')]), _dataset(21, 'b.jdx', [(2, 'b.jdx')])]),
    _analysis(11, 'IR', [_dataset(22, 'c.jdx')])]}]}


class _Res:
    def __init__(self, status, payload=None):
        self.status_code, self._payload, self.text = status, payload, str(payload)

    def json(self):
        return self._payload


class _Session:
    def __init__(self, *responses):
        self.responses, self.puts = list(responses), []

    def put(self, url, data=None, **kw):
        self.puts.append((url, json.loads(data)))
        return self.responses.pop(0)


class _Element:
    delete_dataset = AbstractElement.delete_dataset
    _drop_dataset = staticmethod(AbstractElement._drop_dataset)
    _put_container = AbstractElement._put_container
    _parse_analyses = AbstractElement._parse_analyses
    _saved_id_for = AbstractElement._saved_id_for

    def __init__(self, session):
        self._session, self.is_new, self.id, self.element_type = session, False, 5, 'sample'
        self.json_data = {'id': 5, 'container': json.loads(json.dumps(CONTAINER))}
        self._analyses = self._parse_analyses()

    analyses = property(lambda self: self._analyses)


def _answer(container):
    return _Res(200, {'container': container})


def test_delete_dataset_marks_only_that_dataset_deleted():
    session = _Session(_answer(CONTAINER))
    el = _Element(session)
    analysis = el.analyses.by_id(10)
    other = el.analyses.by_id(11)
    el.delete_dataset(analysis, analysis.datasets[0])
    (url, body), = session.puts
    assert url == '/api/v1/containers/container'
    sent = {c['id']: c for g in body['container']['children'] for c in g['children']}
    flags = {d['id']: d.get('is_deleted', False) for a in sent.values() for d in a['children']}
    assert flags == {20: True, 21: False, 22: False}
    assert [d.id for d in analysis.datasets] == [21] and [c['id'] for c in analysis._data['children']] == [21]
    assert [d.id for d in other.datasets] == [22]


def test_deleting_a_new_dataset_sends_nothing():
    session = _Session()
    el = _Element(session)
    analysis = el.analyses.by_id(10)
    new = _dataset(None, 'new.jdx')
    new['id'] = 'tmp-uuid'
    new['is_new'] = True
    analysis._data['children'].append(new)
    from chemotion_api.elements.abstract_element import Dataset
    ds = Dataset(None, new)
    analysis.datasets.append(ds)
    el.delete_dataset(analysis, ds)
    assert session.puts == [] and [d.id for d in analysis.datasets] == [20, 21]


def test_delete_dataset_refuses_what_is_not_the_elements():
    el = _Element(_Session())
    analysis = el.analyses.by_id(10)
    with pytest.raises(ValueError, match='not one of this analysis'):
        el.delete_dataset(analysis, el.analyses.by_id(11).datasets[0])
    stranger = Analyses(_analysis(99, 'x', []), None)
    with pytest.raises(ValueError, match='not one of this element'):
        el.delete_dataset(stranger, analysis.datasets[0])


def test_a_refused_delete_keeps_the_dataset():
    el = _Element(_Session(_Res(401)))
    analysis = el.analyses.by_id(10)
    with pytest.raises(PermissionError):
        el.delete_dataset(analysis, analysis.datasets[0])
    assert [d.id for d in analysis.datasets] == [20, 21]


def test_spectrum_info_reads_the_loaded_container():
    analysis = _Element(_Session()).analyses.by_id(10)
    info = analysis.spectrum_info()
    assert (info['analysis_id'], info['name'], info['kind'], info['status'], info['content']) == (
        10, 'NMR', '1H', 'ok', 'peak list')
    assert [d['id'] for d in info['datasets']] == [20, 21]
    first = info['datasets'][0]
    assert (first['name'], first['description']) == ('a.jdx', 'd')
    assert first['attachments'] == [{'id': 1, 'filename': 'a.jdx', 'aasm_state': 'idle', 'content_type': 'x',
                                     'filesize': 4, 'thumb': False, 'is_jcamp': True, 'is_peak': False,
                                     'is_edited': False}]
    assert [d['id'] for d in analysis.spectrum_info(dataset_id='21')['datasets']] == [21]
    with pytest.raises(ValueError, match='no dataset 5'):
        analysis.spectrum_info(dataset_id=5)


def test_spectrum_info_downloads_only_jcamp_files_on_request(monkeypatch):
    analysis = _Element(_Session()).analyses.by_id(10)
    analysis.datasets[1].json_data['attachments'].append({'id': 9, 'filename': 'b.png'})
    seen = []
    monkeypatch.setattr(Analyses, '_load_image', lambda self, i: seen.append(i) or b'JDX')
    info = analysis.spectrum_info(include_files=True)
    assert seen == [1, 2] and info['datasets'][0]['attachments'][0]['content'] == b'JDX'
    assert 'content' not in info['datasets'][1]['attachments'][1]
    seen.clear()
    analysis.spectrum_info()
    assert seen == []
