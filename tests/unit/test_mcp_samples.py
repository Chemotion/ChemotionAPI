"""Offline tests of the sample tools (M3.1)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
from mcp_m3_helpers import HOSTILE, check, hostile_stays_literal, rejects  # noqa: E402

from chemotion_api.mcp import catalog  # noqa: E402

NAMES = ["get_sample", "update_sample", "change_sample_structure"]


def test_tools_registered_with_work_package():
    for name in NAMES:
        assert catalog.registry()[name].work_package == "M3.1"
    assert catalog.registry()["get_sample"].effect == "read"
    assert catalog.registry()["update_sample"].effect == "write"
    assert catalog.registry()["change_sample_structure"].effect == "write"


def test_get_sample_renders():
    source = check("get_sample", {"id": 7})
    assert "instance.get_sample(7)" in source
    assert "'structure'" in source                       # default: all parts
    assert "'structure'" not in check("get_sample", {"id": 7, "parts": ["molecule"]})


@pytest.mark.parametrize("args", [{}, {"id": 0}, {"id": "7"}, {"id": 1, "parts": ["bogus"]},
                                  {"id": 1, "parts": ["molecule", "molecule"]}, {"id": 1, "x": 1}])
def test_get_sample_rejects(args):
    rejects("get_sample", args)


def test_update_sample_renders():
    source = check("update_sample", {"id": 3, "fields": {"purity": 0.9, "solvent": [{"name": "CDCl3"}]},
                                     "amount": {"value": 2.5, "unit": "g"},
                                     "segments": {"Seg": {"layer": {"field": 1}}}})
    assert "sample.save()" in source
    assert "'CDCl3'" in source and "samples.written" in source


@pytest.mark.parametrize("args", [
    {"id": 1},                                                            # nothing to change
    {"id": 1, "fields": {}},
    {"id": 1, "fields": {"equivalent": 2}},                               # reaction link field
    {"id": 1, "fields": {"is_restricted": True}},                         # the ELN ignores it on update
    {"id": 1, "fields": {"purity": 0}},
    {"id": 1, "fields": {"purity": 1.5}},
    {"id": 1, "fields": {"solvent": [{"name": "a", "smiles": "b"}]}},
    {"id": 1, "amount": {"value": -1, "unit": "g"}},
    {"id": 1, "amount": {"value": 1, "unit": "Equivalent"}},
    {"id": 1, "amount": {"value": 1}},
])
def test_update_sample_rejects(args):
    rejects("update_sample", args)


def test_update_sample_hostile():
    hostile_stays_literal("update_sample", {"id": 1, "fields": {"description": HOSTILE}})
    hostile_stays_literal("update_sample", {"id": 1, "segments": {HOSTILE: {"l": {"f": 1}}}})


def test_change_structure_renders_both_forms():
    assert "create_molecule_by_smiles('CCO')" in check("change_sample_structure", {"id": 2, "smiles": "CCO"})
    assert "create_molecule_by_molfile(" in check("change_sample_structure", {"id": 2, "molfile": "x"})


@pytest.mark.parametrize("args", [{"id": 1}, {"id": 1, "smiles": "C", "molfile": "x"}, {"id": 1, "smiles": ""}])
def test_change_structure_rejects(args):
    rejects("change_sample_structure", args)


def test_change_structure_hostile():
    hostile_stays_literal("change_sample_structure", {"id": 1, "smiles": HOSTILE})
    hostile_stays_literal("change_sample_structure", {"id": 1, "molfile": HOSTILE})


# --- client: Sample.load_image falls back to the molecule's image -------------------------------

class _Resp:
    status_code = 200
    content = b'<svg/>'

    def __init__(self, body=None):
        self._body = body

    def json(self):
        return self._body


class _Session:
    def __init__(self):
        self.urls = []
        self.record = None

    def get(self, url, **kw):
        self.urls.append(url)
        return _Resp(self.record)


def _sample(**json_data):
    from types import SimpleNamespace

    from test_sample_properties import SEGMENTS, SESSION, _sample_json

    from chemotion_api.elements.sample import Sample
    session = _Session()
    data = _sample_json(1, **json_data)
    session.record = data
    return Sample(SEGMENTS, SimpleNamespace(**vars(SESSION), get=session.get), json_data=data), session


def test_load_image_uses_the_molecule_image_without_a_sample_image():
    """A sample whose structure was changed has no `sample_svg_file`; it used to request `/images/samples/None`."""
    sample, session = _sample(sample_svg_file=None, molecule={'id': 2, 'molecule_svg_file': 'abc.svg'})
    assert sample.load_image().content == b'<svg/>'
    assert session.urls[-1] == '/images/molecules/abc.svg'


def test_load_image_without_any_image_raises():
    sample, _ = _sample(sample_svg_file=None, molecule={'id': 2})
    with pytest.raises(ValueError, match='no structure image'):
        sample.load_image()
