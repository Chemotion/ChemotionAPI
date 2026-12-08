"""Plain-data helpers for the lab-data tools (M4.2): spectrum information and safety data of samples."""
from __future__ import annotations

from typing import Any

from chemotion_api import Instance
from chemotion_api.mcp.data import analyses as analyses_data
from chemotion_api.mcp.data.common import plain
from chemotion_api.utils import normalise_range_value

#: Vendors of safety data sheets: ``(vendor name, key of the vendor's product info in the chemical record)``.
VENDORS: dict[str, tuple[str, str]] = {'Merck': ('Merck', 'merckProductInfo'),
                                       'Thermofisher': ('Thermofisher', 'alfaProductInfo')}


def _molecule(data: dict[str, Any]) -> dict[str, Any]:
    molecule = data.get('molecule') or {}
    return {'smiles': molecule.get('cano_smiles'), 'inchikey': molecule.get('inchikey'),
            'formula': molecule.get('sum_formular'), 'molecular_weight': molecule.get('molecular_weight'),
            'names': molecule.get('names')}


def structure(record: Any) -> dict[str, Any] | None:
    """The structure an analysis belongs to, to interpret its spectrum against.

    A sample gives its molecule (``smiles``, ``inchikey``, ``formula``, ``molecular_weight``, ``names``); a reaction
    its ``materials`` (``role``, ``short_label`` and the same molecule fields); any other record ``None``.
    """
    data = record.json_data or {}
    if record.element_type == 'sample':
        return _molecule(data)
    if record.element_type == 'reaction':
        roles = ('starting_materials', 'reactants', 'products', 'solvents')
        return {'materials': [{'role': role, 'short_label': s.get('short_label')} | _molecule(s)
                              for role in roles for s in data.get(role) or []]}
    return None


def spectrum(record: Any, analysis_id: int, dataset_id: int | None = None,
             include_files: bool = False) -> dict[str, Any]:
    """What the ELN holds about the spectrum of an analysis (or one dataset): see
    :meth:`chemotion_api.elements.abstract_element.Analyses.spectrum_info`, plus ``type``, ``id``, ``short_label``
    of the record and its :func:`structure`.

    :raises LookupError: for an analysis or dataset the record does not have.
    """
    analysis = analyses_data.find(record, analysis_id)
    if dataset_id is not None:
        analyses_data.find_dataset(analysis, dataset_id)
    info = analysis.spectrum_info(include_files=include_files, dataset_id=dataset_id)
    out = {'type': record.element_type, 'id': record.id, 'short_label': getattr(record, 'short_label', None),
           'structure': structure(record)} | info
    return out if include_files else plain(out)


def _physical(sample: Any) -> dict[str, Any]:
    data = sample.json_data or {}
    xref = data.get('xref') or {}

    def rng(value: Any) -> Any:
        return normalise_range_value(value) if isinstance(value, str) else value

    return {'melting_point': rng(data.get('melting_point')), 'boiling_point': rng(data.get('boiling_point')),
            'flash_point': plain(xref.get('flash_point')), 'density': data.get('density'),
            'refractive_index': plain(xref.get('refractive_index')), 'solubility': plain(xref.get('solubility')),
            'form': plain(xref.get('form')), 'color': plain(xref.get('color'))}


def safety_data(instance: Instance, sample_ids: list[int], extract: bool = False) -> list[dict[str, Any]]:
    """The safety data the ELN stores for samples (their Chemicals tab) and their physical properties.

    :param extract: also read H/P statements and section 9 data out of each stored safety data sheet
        (the server's PDF service; needs it to run, a scanned PDF cannot be read).
    :return: one dict per id, in order: ``sample_id``, ``short_label``, ``name``, ``cas``, ``has_chemical_record``,
        ``vendor``, ``safety_phrases`` (``{pictograms, h_statements, p_statements}`` or ``None``), ``safety_sheets``
        (stored paths), ``physical``, and with ``extract`` ``extracted`` (``{path: result or {'error': text}}``).
        A sample you may not read the Chemicals tab of has ``error`` instead of the chemical fields.
    """
    out = []
    for sample_id in sample_ids:
        sample = instance.get_sample(sample_id)
        sample.load()
        row: dict[str, Any] = {'sample_id': sample.id, 'short_label': sample.short_label, 'name': sample.name}
        try:
            chemical = sample.get_chemical()
        except PermissionError as e:
            out.append(row | {'error': str(e), 'physical': _physical(sample)})
            continue
        data = chemical.data
        row |= {'cas': chemical.cas or next(iter((sample.json_data.get('molecule') or {}).get('cas') or []), None),
                'has_chemical_record': chemical.exists, 'vendor': data.get('vendor'),
                'safety_phrases': plain(data.get('safetyPhrases')), 'safety_sheets': chemical.safety_sheets,
                'physical': _physical(sample)}
        if extract:
            extracted: dict[str, Any] = {}
            for path in chemical.safety_sheets:
                try:
                    extracted[path] = plain(instance.extract_safety_sheet(path))
                except (ValueError, ConnectionError) as e:
                    extracted[path] = {'error': str(e)}
            row['extracted'] = extracted
        out.append(row)
    return out


def set_vendor_info(chemical: Any, cas: str, vendor_product: str, vendor_info: dict[str, Any]) -> None:
    """Prepare a chemical record for ``Sample.save_vendor_safety_sheet``: set its CAS number and the vendor's
    product info under ``vendor_product`` in its data. Nothing is sent.

    :raises ValueError: if ``vendor_info`` lacks ``vendor``, ``sdsLink`` or ``productNumber``.
    """
    missing = [k for k in ('vendor', 'sdsLink', 'productNumber') if not vendor_info.get(k)]
    if missing:
        raise ValueError(f'The vendor info needs {", ".join(missing)}.')
    chemical.cas = cas
    chemical.data[vendor_product] = dict(vendor_info)


def written(sample: Any, chemical: Any) -> dict[str, Any]:
    """The result of ``save_safety_sheet``: ``{'sample_id', 'cas', 'safety_sheets'}``."""
    return {'sample_id': sample.id, 'cas': chemical.cas, 'safety_sheets': chemical.safety_sheets}
