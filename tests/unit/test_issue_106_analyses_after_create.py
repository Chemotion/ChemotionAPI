"""Issue #106: analyses added to an element right after its first save were lost on the next save.

The create response's containers carry no ``is_new``, and the client merged that response into the
container it had sent, so the root and analyses containers kept ``is_new: True``. The ELN's update
route ignores a root container marked new (``Usecases::Containers::UpdateDatamodel#resolve_root``),
so the analyses were dropped without an error. The element now takes the container from the server.
"""
import copy
import json
import os
from types import SimpleNamespace

import chemotion_api.elements.empty_elements as empty_elements
from chemotion_api.elements.empty_elements import init_container
from chemotion_api.elements.research_plan import ResearchPlan
from chemotion_api.elements.sample import Sample

SEGMENTS = SimpleNamespace(all_classes=[])


class _Res:
    def __init__(self, status, payload):
        self.status_code, self._payload = status, payload
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


class _Session:
    """Answers the create with a server-shaped record and records what each request sent."""
    _host_url = 'http://localhost'
    schema_manager = SimpleNamespace(generate_model_type=lambda *args: 'chemotion:type')

    def __init__(self, record_key, record):
        self.record_key, self.record, self.sent = record_key, record, []

    def post(self, url, data=None, **kwargs):
        self.sent.append(('POST', url, json.loads(data)))
        return _Res(201, {self.record_key: copy.deepcopy(self.record)})

    def put(self, url, data=None, **kwargs):
        self.sent.append(('PUT', url, json.loads(data)))
        return _Res(200, {self.record_key: copy.deepcopy(self.record)})


def _server_container(*analyses):
    """A container as the ELN serialises it (Entities::ContainerEntity): ids, no `is_new`."""
    return {'id': 501, 'name': 'new', 'container_type': 'root', 'description': '',
            'extended_metadata': {'report': True},
            'children': [{'id': 502, 'name': 'new', 'container_type': 'analyses', 'description': '',
                          'extended_metadata': {'report': True}, 'children': list(analyses)}]}


def _server_analysis(container_id, name):
    return {'id': container_id, 'name': name, 'container_type': 'analysis', 'description': '',
            'extended_metadata': {'report': True, 'kind': '', 'status': '', 'content': {'ops': []}},
            'children': [], 'code_log': None}


def _new_sample(record_container):
    with open(os.path.join(os.path.dirname(empty_elements.__file__), 'sample.json')) as f:
        data = json.load(f)
    data |= {'container': init_container(), 'collection_id': 7, 'short_label': 'S-new', 'segments': [],
             'molecule': {'id': 1, 'molecular_weight': 46.07}, 'molecule_id': 1}
    data['metrics'] = 'mmmm'
    record = copy.deepcopy(data) | {'id': 42, 'is_new': False, 'container': record_container}
    record.pop('is_new')
    if record_container is None:
        del record['container']
    session = _Session('sample', record)
    return Sample(SEGMENTS, session, json_data=data), session


def _new_research_plan(record_container):
    data = {'type': 'research_plan', 'is_new': True, 'name': 'Plan', 'body': [], 'user_labels': [],
            'container': init_container(), 'collection_id': 7, 'segments': [], 'attachments': []}
    record = {k: copy.deepcopy(v) for k, v in data.items() if k != 'is_new'}
    record |= {'id': 43, 'container': record_container}
    session = _Session('research_plan', record)
    return ResearchPlan(SEGMENTS, session, json_data=data), session


def _root(payload):
    return payload['container']


def test_an_analysis_added_after_creating_a_sample_is_sent_under_the_saved_root():
    sample, session = _new_sample(_server_container())
    sample.save()
    sample.analyses.add_analyses('A1')
    sample.save()
    method, _url, payload = session.sent[-1]
    assert method == 'PUT'
    root = _root(payload)
    # The update route skips a root marked new, and everything under it with it.
    assert not root.get('is_new') and root['id'] == 501
    group = root['children'][0]
    assert not group.get('is_new') and group['id'] == 502
    assert [(a['name'], a['is_new']) for a in group['children']] == [('A1', True)]


def test_the_same_holds_for_other_element_types():
    plan, session = _new_research_plan(_server_container())
    plan.save()
    plan.analyses.add_analyses('A1')
    plan.save()
    root = _root(session.sent[-1][2])
    assert not root.get('is_new') and root['id'] == 501
    assert [a['name'] for a in root['children'][0]['children']] == ['A1']


def test_the_sample_reads_its_container_from_the_create_response():
    sample, _session = _new_sample(_server_container())
    sample.save()
    assert sample.json_data['container'] == _server_container()


def test_an_analysis_added_before_the_create_is_created_once():
    """Unchanged: it goes with the POST, and the next save updates it rather than adding it again."""
    sample, session = _new_sample(_server_container(_server_analysis(503, 'B1')))
    sample.analyses.add_analyses('B1')
    sample.save()
    posts = [p for m, _u, p in session.sent if m == 'POST']
    assert [a['name'] for a in _root(posts[0])['children'][0]['children']] == ['B1']
    assert [a.name for a in sample.analyses] == ['B1'] and not sample.analyses[0].is_new
    sample.save()
    analyses = _root(session.sent[-1][2])['children'][0]['children']
    assert [(a['id'], a.get('is_new', False)) for a in analyses] == [(503, False)]


def test_a_create_response_without_a_container_keeps_the_sent_one():
    """Unchanged: nothing to take from the server, so the container stays as it was merged."""
    sample, _session = _new_sample(None)
    sent_root_id = sample.json_data['container']['id']
    sample.save()
    assert sample.json_data['container']['id'] == sent_root_id
