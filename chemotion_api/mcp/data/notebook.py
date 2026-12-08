"""Plain-data helpers for the notebook tools (M4.4)."""
from __future__ import annotations

from typing import Any

from chemotion_api.notebook import Findings


def report(findings: Findings) -> dict[str, Any]:
    """The result of ``check_entries``: ``{'checked': {type: records examined}, 'truncated', 'count',
    'findings': [{type, id, short_label, check, message}]}``."""
    return {'checked': dict(findings.checked), 'truncated': findings.truncated, 'count': len(findings),
            'findings': [dict(f) for f in findings]}
