import copy
import json
import uuid

from chemotion_api.connection import Connection, request_error
from chemotion_api.elements.sample import MoleculeManager
import os.path
from chemotion_api.user import User

from chemotion_api.elements.empty_elements import init_container
from chemotion_api.elements.registry import registered_element_types

from chemotion_api.utils import resource_path
from chemotion_api.utils.solvent_manager import get_solvent_list, get_solvent_info


class ElementManager:

    def __init__(self, session: Connection):
        self._session = session
        self._all_classes = None
        self._all_types = None
        self.is_loaded = False

    @property
    def all_classes(self) -> dict[str, dict]:
        if self._all_classes is None:
            self._all_classes = self.get_all_classes()
            self.is_loaded = True
        return self._all_classes

    def reload(self):
        """
        Clears the cached element types, e.g. after a generic element template was created, released or
        (de)activated. They are loaded again from the server on the next access.
        """
        self._all_classes = None
        self._all_types = None
        self.is_loaded = False

    @property
    def all_types(self) -> list[str]:
        """
        Generates a list af all JSON LD types in the system.
        :return: List of JSON LD types
        """
        if self._all_types is None:
            self._all_types = []
            for name, versions in  self.all_version_of_generic_class.items():
                for v in versions:
                    self._all_types.append(self._session.schema_manager.generate_model_type(name, v))
            self._all_types.sort(reverse=True)

        return self._all_types

    @property
    def all_version_of_generic_class(self) -> dict[str, set[str]]:
        version_list = {}
        for name, class_obj in self.all_classes.items():
            if not class_obj['is_generic']:
                version_list[name] = {None}
            elif 'id' in class_obj:
                version_list[name] = set()
                res = self._session.get(
                    "/api/v1/generic_elements/klass_revisions.json",
                    params={'id': class_obj['id'], 'klass': 'ElementKlass'})
                if res.status_code != 200:
                    raise request_error(res, f'loading the revisions of generic element klass {name!r}')
                for revision in res.json()['revisions']:
                    if revision['version'] is not None:
                        version_list[name].add(revision['version'])
        return version_list


    @staticmethod
    def _builtin_klass(name: str) -> dict:
        """The entry for a built-in element type the server's list leaves out, with the label and
        icon the ELN's own entry has (``GenericElementsInit``: ``name.titleize``)."""
        label = name.replace('_', ' ').title()
        return {'name': name, 'label': label, 'desc': f'ELN {label}', 'icon_name': f'icon-{name}',
                'klass_prefix': '', 'is_generic': False}

    def get_all_classes(self):
        """
        The element types: every type ``/api/v1/generic_elements/klasses.json`` lists, then each
        built-in type the client models that the list leaves out, then ``generic_element``.

        The list holds the *active* rows of LabIMotion's ``element_klasses`` table, and the built-in
        types are rows there as well. A server lists no ``sample`` when that row is deactivated
        (``de_activate_klass`` accepts any element klass) or missing, but its routes still work, so
        a built-in type never depends on the list.
        """
        get_url = "/api/v1/generic_elements/klasses.json"
        res = self._session.get(get_url)
        if res.status_code != 200:
            raise request_error(res, 'loading the generic element klasses')
        all_classes = {}
        for x in res.json()['klass']:
            all_classes[x['name']] = x
        for name in registered_element_types():
            if name not in all_classes:
                all_classes[name] = self._builtin_klass(name)
        all_classes['generic_element'] = {
            'is_generic': True,
            'name': 'generic_element',
            'label': 'generic_element'
        }

        return all_classes

    def _init_container(self):
        return init_container()

    def _get_user(self):
        u = User.load_me(self._session)
        return u

    def get_next_shot_label(self, type_name, session=None, _old_session=None):
        """
        The next short label the current user's next element of this type gets.

        :param type_name: the element type, e.g. ``sample``
        :param session: unused; kept so existing calls keep working
        :param _old_session: unused; takes the session of the old call form below
        :return: the next short label
        """
        if isinstance(type_name, ElementManager):
            # The old staticmethod took the manager explicitly: `manager.get_next_shot_label(manager,
            # 'sample', session)` binds the manager to `type_name` and the type to `session` now.
            type_name = session
        return self._get_short_label(type_name)

    def _get_short_label(self, type_name):
        return self._get_user().get_next_short_label(type_name)

    def build_new(self, type_name, collection_id):
        class_obj = self.all_classes[type_name]
        data = {}
        if not class_obj['is_generic']:
            json_path = os.path.join(resource_path(__file__), 'elements/empty_elements', type_name + '.json')
            if os.path.exists(json_path):
                with open(json_path) as f:
                    data = json.loads(f.read())
            if type_name == 'wellplate':
                data['wells'] = []
                for y in range(1, 9):
                    for x in range(1, 13):
                        data['wells'].append({
                            "id": uuid.uuid4().__str__(),
                            "is_new": True,
                            "type": "well",
                            "position": {
                                "x": x,
                                "y": y
                            },
                            "readouts": [],
                            "sample": None
                        })
        else:
            res = self._session.get('/api/v1/generic_elements/klass.json', params={'name': type_name})
            if res.status_code != 200:
                raise request_error(res, f'loading the generic element type "{type_name}"')
            # An unknown name answers 200 with `{"klass": null}`; a server-side failure with
            # `{"klass": []}`.
            klass_obj = res.json().get('klass')
            if not isinstance(klass_obj, dict):
                raise ValueError(f'The server has no generic element type "{type_name}" '
                                 f'(it may have been deleted since the element types were loaded).')
            # A klass never released has `properties_release` null, or `{}` (the column default)
            release = klass_obj.get('properties_release')
            if not isinstance(release, dict) or not isinstance(release.get('layers'), dict):
                raise ValueError(f'The generic element type "{type_name}" has no released template, '
                                 f'so no element can be created from it. Release the template first.')
            properties_release = copy.deepcopy(klass_obj['properties_release'])
            for key, layer in klass_obj['properties_release']['layers'].items():
                if not layer['wf']:
                    properties_release['layers'][key]['ai'] = []
                else:
                    del properties_release['layers'][key]
            data = {
                "type": type_name,
                "is_new": True,
                "name": f"New {klass_obj['label']}",
                "can_copy": True,
                "klassType": "GenericEl",
                "element_klass": klass_obj,
                "element_klass_id": klass_obj['id'],
                "properties": properties_release,
                "properties_release": klass_obj['properties_release'],
                "attachments": [],
                "files": [],
            }

        data['container'] = self._init_container()
        data['collection_id'] = collection_id
        data['short_label'] = self._get_short_label(type_name)
        data['segments'] = []
        return data

    def build_solvent_sample(self, name, collection_id):
        solvent_info = get_solvent_info(name)
        sample_data = self.build_new('sample', collection_id)

        mol = MoleculeManager(self._session).create_molecule_by_smiles(solvent_info['smiles'], solvent_info['density'])

        sample_data['molecule'] = mol
        sample_data['density'] = solvent_info['density']
        sample_data['external_label'] = f'{name}'
        sample_data['short_label'] = 'solvent'
        sample_data['show_label'] = False
        sample_data['reference'] = False
        sample_data['is_split'] = True

        return sample_data

    @classmethod
    def get_solvent_list(cls):
        return get_solvent_list()
