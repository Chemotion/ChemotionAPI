"""Advanced search over the element types the sample and reaction searchers do not cover (G6).

``POST /api/v1/search/advanced``, the UI's advanced search. :class:`AdvancedSearcher` is the same
builder as :class:`~chemotion_api.search.sample.SampleSearcher`, with the text fields of one element
type taken from a table (:data:`ADVANCED_FIELDS`, from the ELN's search field data).
"""
from __future__ import annotations

from typing import Any

from chemotion_api.connection import Connection
from chemotion_api.element_manager import ElementManager
from chemotion_api.search.search_helper import SearchHelperBase
from chemotion_api.search.utils import EnumConnector, EnumMatch, new_base_field


def _text(column: str, label: str, table: str | None = None, **extra: Any) -> dict[str, Any]:
    field: dict[str, Any] = {'column': column, 'label': label, 'type': 'text', 'advanced': True}
    if table:
        field['table'] = table
    return field | extra


_SBMM = 'sequence_based_macromolecule_samples'
_DD = 'device_descriptions'
_CM = 'cellline_materials'
_CS = 'cellline_samples'

#: Per element type: the ELN's ``table`` and the key of its block in the answer, and the searchable
#: text fields by name (the keyword of :meth:`AdvancedSearcher.add_search_condition`).
ADVANCED_FIELDS: dict[str, dict[str, Any]] = {
    'wellplate': {'table': 'wellplates', 'result': 'wellplates', 'fields': {
        'name': _text('name', 'Name'),
        'short_label': _text('short_label', 'Short Label'),
        'readout_titles': _text('readout_titles', 'Readout Titles'),
        'description': _text('plain_text_description', 'Description'),
        'private_note': _text('content', 'Private Note'),
    }},
    'screen': {'table': 'screens', 'result': 'screens', 'fields': {
        'name': _text('name', 'Name'),
        'collaborator': _text('collaborator', 'Collaborator'),
        'requirements': _text('requirements', 'Requirements'),
        'conditions': _text('conditions', 'Conditions'),
        'result': _text('result', 'Result'),
        'description': _text('plain_text_description', 'Description'),
        'private_note': _text('content', 'Private Note'),
    }},
    'research_plan': {'table': 'research_plans', 'result': 'research_plans', 'fields': {
        'name': _text('name', 'Name'),
        'text': _text('body', 'Text', opt='ops'),
        'private_note': _text('content', 'Private Note'),
    }},
    'device_description': {'table': _DD, 'result': _DD, 'fields': {
        'name': _text('name', 'Name', _DD),
        'short_label': _text('short_label', 'Short label', _DD),
        'vendor_device_name': _text('vendor_device_name', 'Vendor device name', _DD),
        'vendor_device_id': _text('vendor_device_id', 'Vendor device id', _DD),
        'serial_number': _text('serial_number', 'Serial number', _DD),
        'vendor_company_name': _text('vendor_company_name', 'Vendor company name', _DD),
    }},
    'sequence_based_macromolecule_sample': {'table': _SBMM, 'result': _SBMM, 'fields': {
        'name': _text('name', 'Name', _SBMM),
        'function_or_application': _text('function_or_application', 'Function or application', _SBMM),
        'supplier': _text('supplier', 'Supplier', _SBMM),
        'organism': _text('organism', 'Organism', _SBMM),
        'strain': _text('strain', 'Strain', _SBMM),
        'tissue': _text('tissue', 'Tissue', _SBMM),
    }},
    'cell_line': {'table': 'cell_lines', 'result': 'cell_lines', 'fields': {
        'material_name': _text('name', 'Cell line name', _CM, key='material'),
        'source': _text('source', 'Source', _CM),
        'organism': _text('organism', 'Organism', _CM),
        'tissue': _text('tissue', 'Tissue', _CM),
        'disease': _text('disease', 'Disease', _CM),
        'cell_type': _text('cell_type', 'Cell type', _CM),
        'sample_name': _text('name', 'Name of specific sample', _CS, key='sample'),
        'sample_description': _text('description', 'Description', _CS),
    }},
}


class AdvancedSearcher(SearchHelperBase):
    """Advanced search for wellplates, screens, research plans, device descriptions, SBMM samples and
    cell line samples. Use :meth:`chemotion_api.Instance.search_advanced` to create one; for samples
    and reactions use :meth:`~chemotion_api.Instance.search_sample` and
    :meth:`~chemotion_api.Instance.search_reaction`.

    >>> (instance.search_advanced('wellplate').in_collection(12)
    ...  .add_search_condition(EnumMatch.LIKE, EnumConnector.AND, name='plate')
    ...  .find_max(10).request())
    """

    def __init__(self, connection: Connection, element_manager: ElementManager, root_collection_id: int,
                 element_type: str):
        if element_type not in ADVANCED_FIELDS:
            raise ValueError(f'No advanced search for {element_type!r}; use one of {", ".join(ADVANCED_FIELDS)}'
                             f' (samples and reactions have search_sample() and search_reaction()).')
        super().__init__(connection, element_manager, root_collection_id)
        self.element_type = element_type
        self.element_type_res = ADVANCED_FIELDS[element_type]['result']

    @property
    def fields(self) -> list[str]:
        """The names of the fields this searcher can compare."""
        return list(ADVANCED_FIELDS[self.element_type]['fields'])

    def add_search_condition(self, match: EnumMatch, connector: EnumConnector,  # type: ignore[override]
                             **field_values: str | None) -> AdvancedSearcher:
        """Adds a condition for each given field. Fields set to ``None`` are ignored.

        :param match: how the field is compared with the value
        :param connector: how the condition is connected with the conditions before it
        :param field_values: field name = search value, one of :attr:`fields`
        :raises ValueError: for a field this element type does not have.
        """
        for name in field_values:
            if name not in ADVANCED_FIELDS[self.element_type]['fields']:
                raise ValueError(f'{self.element_type} has no advanced search field {name!r}; '
                                 f'use one of {", ".join(self.fields)}')
        super().add_search_condition(match, connector, **field_values)
        return self

    def new_field(self, match: EnumMatch, connector: str, field_name: str, value: Any) -> dict[str, Any]:
        spec = ADVANCED_FIELDS[self.element_type]
        return new_base_field(match, connector, value) | {
            'table': spec['table'],
            'element_id': 0,
            'field': dict(spec['fields'][field_name]),
            'unit': '',
        }
