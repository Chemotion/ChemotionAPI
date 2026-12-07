"""Plain-data conversion shared by every tool area."""
import datetime
import enum
import math
from collections.abc import Mapping
from typing import Any

from chemotion_api.elements.abstract_element import AbstractElement

_MAX_DEPTH = 20


def element_summary(element: AbstractElement) -> dict[str, Any]:
    """The compact identity of a record: ``type``, ``id``, ``name`` and ``short_label``."""
    return {
        "type": element.element_type,
        "id": element.id,
        "name": _attr(element, "name"),
        "short_label": _attr(element, "short_label"),
    }


def plain(value: Any, _depth: int = 0) -> Any:
    """``value`` as JSON-compatible data: dicts with str keys, lists, str, int, float, bool, None.

    Records become :func:`element_summary` dicts, dates ISO strings, enums their value, pydantic
    models their JSON dump, non-finite floats ``None``; anything else its ``str``. A non-str key
    that stringifies like another key is kept as its ``repr``. Nesting deeper than 20 levels is cut off as
    ``"…"``.
    """
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if _depth >= _MAX_DEPTH:
        return "…"
    if isinstance(value, AbstractElement):
        return element_summary(value)
    if isinstance(value, enum.Enum):
        return plain(value.value, _depth + 1)
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        try:
            return plain(dump(mode="json"), _depth + 1)
        except (TypeError, ValueError):  # PydanticSerializationError is a ValueError
            pass
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for k, v in value.items():
            key = k if isinstance(k, str) else str(k)
            if key in out:  # a non-str key that stringifies like another key: keep both
                key = repr(k)
            out[key] = plain(v, _depth + 1)
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        return [plain(v, _depth + 1) for v in value]
    return str(value)


def _attr(element: AbstractElement, name: str) -> Any:
    try:
        return plain(getattr(element, name, None))
    except (AttributeError, KeyError, TypeError):
        return None
