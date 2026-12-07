"""Offline tests of chemotion_api.mcp.data.common."""
import datetime
import enum
import json

from chemotion_api.mcp.data import common


class Colour(enum.Enum):
    RED = "red"


class Opaque:
    def __str__(self):
        return "opaque"


def test_plain_makes_json_compatible_data():
    value = {"a": [1, 2.5, None, True], 3: (Colour.RED, datetime.date(2026, 12, 7)), "o": Opaque(), "s": {"x"}}
    out = common.plain(value)
    assert out == {"a": [1, 2.5, None, True], "3": ["red", "2026-12-07"], "o": "opaque", "s": ["x"]}
    json.dumps(out)


def test_plain_cuts_off_deep_nesting():
    deep: list = []
    node = deep
    for _ in range(50):
        node.append([])
        node = node[0]
    json.dumps(common.plain(deep))


def test_plain_uses_pydantic_dump():
    from pydantic import BaseModel

    class M(BaseModel):
        when: datetime.datetime

    assert common.plain(M(when=datetime.datetime(2026, 1, 2, 3, 4))) == {"when": "2026-01-02T03:04:00"}


def test_plain_keeps_clashing_keys_and_drops_non_finite_floats():
    assert common.plain({1: "a", "1": "b"}) == {"1": "a", "'1'": "b"}
    assert common.plain([float("nan"), float("inf"), 1.5]) == [None, None, 1.5]
    json.dumps(common.plain({"x": float("-inf")}), allow_nan=False)
