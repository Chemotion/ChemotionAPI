"""Plain-data helpers for ``list_element_klasses`` (M5.1): the LabIMotion templates as listed rows."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from chemotion_api import Instance
from chemotion_api.labImotion.base_generic_obj import GenericObj
from chemotion_api.mcp.data.common import plain


def _layers(klass: GenericObj) -> list[dict[str, Any]]:
    """The layers of the klass's draft template with a summary of each field."""
    props = klass.properties
    if props is None:
        return []
    return [{'key': layer.key, 'label': layer.label, 'position': layer.position, 'cols': layer.cols,
             'fields': [{'field': f.field, 'label': f.label, 'type': plain(f.field_type), 'required': f.required}
                        for f in layer.fields]}
            for layer in props.layers]


def _released(klass: GenericObj) -> bool:
    """Whether the klass has a released version. The release copy is parsed on first access and may not parse
    (old templates); it still exists then, and one such klass must not fail the whole listing."""
    try:
        return klass.release is not None
    except Exception:  # noqa: BLE001 - any parse failure of the stored release copy
        return True


def klass_row(kind: str, klass: GenericObj, with_layers: bool = False) -> dict[str, Any]:
    """One template as ``{kind, id, name, label, klass_prefix, icon_name, desc, version, identifier, uuid,
    is_active, is_generic, released}``, plus ``element_klass`` (a segment's element type), ``ols_term_id`` (a
    dataset's ontology term) and, with ``with_layers``, ``layers``.

    ``released`` says the template has a released version (``version`` is that release's number); a draft
    that was never released has ``released`` false. ``name`` is set for element klasses only.
    """
    row: dict[str, Any] = {
        'kind': kind, 'id': klass.id, 'name': getattr(klass, 'name', None), 'label': klass.label,
        'klass_prefix': getattr(klass, 'klass_prefix', None), 'icon_name': getattr(klass, 'icon_name', None),
        'desc': klass.desc, 'version': klass.version, 'identifier': klass.identifier, 'uuid': klass.uuid,
        'is_active': klass.is_active, 'is_generic': klass.is_generic, 'released': _released(klass),
    }
    if kind == 'segment':
        row['element_klass'] = getattr(klass, 'element_klass').name
    if kind == 'dataset':
        row['ols_term_id'] = getattr(klass, 'ols_term_id')
    if with_layers:
        row['layers'] = _layers(klass)
    return row


def klass_rows(instance: Instance, kind: str, active_only: bool = True, generic_only: bool = False,
               match: str | None = None, with_layers: bool = False) -> list[dict[str, Any]]:
    """The element, segment or dataset klasses of the ELN as :func:`klass_row` rows, sorted by label.

    :param kind: ``'element'``, ``'segment'`` or ``'dataset'``.
    :param active_only: leave out deactivated templates.
    :param generic_only: leave out the built-in element types (``sample``, ``reaction``, ...).
    :param match: keep klasses whose name, label or description contains this text (case ignored).
    """
    manager = instance.generic_manager()
    loaders: dict[str, Callable[[], Sequence[GenericObj]]] = {
        'element': manager.load_all_elements, 'segment': manager.load_all_segments,
        'dataset': manager.load_all_datasets}
    loaded = loaders[kind]()
    needle = match.lower() if match else None
    rows = []
    for klass in loaded:
        if (active_only and not klass.is_active) or (generic_only and not klass.is_generic):
            continue
        row = klass_row(kind, klass, with_layers)
        if needle and not any(needle in str(row[k] or '').lower() for k in ('name', 'label', 'desc')):
            continue
        rows.append(row)
    return sorted(rows, key=lambda r: (str(r['label'] or '').lower(), r['id']))
