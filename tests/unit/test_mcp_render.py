"""Offline tests of chemotion_api.mcp.render: literals and the snippet builder."""
import ast
import math

import pytest

from chemotion_api.mcp.render import Snippet, client_version, lit

ROUND_TRIPS = [
    "", "plain", "it's", 'say "hi"', "back\\slash", "a\nb\r\nc", "tab\t", "\x00", "nul\x00mid",
    "é ü 日本語 🧪   \u0085", "\ud800", "'''", '"""', "\\", "\\'", "{x}", "%s", "# comment",
    0, 1, -1, 2 ** 80, -(2 ** 80), 10 ** 30, 0.0, -0.0, 1.5, 1e-300, 1e300, 0.1 + 0.2,
    True, False, None, [], {}, [1, [2, [3]]], {"a": {"b": [None, True, 1, 1.0, "x"]}},
    {"k'\"": "v\n", "": ""}, [True, 1, False, 0],
]


@pytest.mark.parametrize("value", ROUND_TRIPS, ids=lambda v: repr(v)[:30])
def test_lit_round_trip(value):
    text = lit(value)
    back = ast.literal_eval(text)
    assert type(back) is type(value)
    assert repr(back) == repr(value)


def test_bool_and_int_keep_their_type():
    assert lit(True) == "True" and lit(1) == "1"
    assert lit([True, 1]) == "[True, 1]"


def test_negative_zero_keeps_its_sign():
    assert lit(-0.0) == "-0.0"


@pytest.mark.parametrize("value", [
    math.nan, math.inf, -math.inf, [math.nan], {"a": math.inf},
    {1: "x"}, {None: 1}, {("a",): 1}, (1, 2), {1, 2}, b"bytes", bytearray(b"x"), object(), 1 + 2j,
    lambda: 0, len, range(3), [object()], {"a": {1, 2}},
])
def test_lit_refuses(value):
    with pytest.raises(ValueError):
        lit(value)


def test_lit_refuses_subclasses():
    class S(str):
        def __repr__(self):
            return "__import__('os')"

    class I(int):
        pass

    for v in (S("x"), I(3), [S("x")]):
        with pytest.raises(ValueError):
            lit(v)


def test_lit_refuses_too_deep_nesting():
    deep: list = []
    for _ in range(100_000):
        deep = [deep]
    with pytest.raises((ValueError, RecursionError)):
        lit(deep)


HOSTILE = [
    "'); instance.delete(…'", "__import__('os').system('x')", "'''", '"""', "\n# Effect:", "\\'); evil() #",
    "x'\nimport os\nos.system('x')\n'", "\x00", " instance.delete(1)",
]


@pytest.mark.parametrize("text", HOSTILE)
def test_hostile_string_stays_in_one_literal(text):
    s = Snippet("probe", "read")
    s.assign("result", f"instance.get_reaction({lit(text)})")
    tree = ast.parse(s.source())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert len(calls) == 1
    assert [type(n).__name__ for n in tree.body] == ["Assign"]
    assert ast.literal_eval(calls[0].args[0]) == text


def test_snippet_header_and_newline():
    src = Snippet("get_reaction", "read").assign("result", "instance.get_reaction(1)").source()
    lines = src.split("\n")
    assert lines[0] == f"# chemotion_api {client_version()} · get_reaction (read)"
    assert lines[1] == "result = instance.get_reaction(1)"
    assert src.endswith("\n") and not src.endswith("\n\n")


def test_snippet_order_and_deterministic():
    def build():
        return (Snippet("t", "destructive", "deletes sample 1")
                .add_import("chemotion_api", "Instance").add_import("json")
                .add_import("chemotion_api", "Instance")
                .assign("result", "None").source())
    first = build()
    assert first == build()
    assert first.split("\n")[1:5] == ["# Effect: deletes sample 1", "from chemotion_api import Instance",
                                      "import json", "result = None"]


@pytest.mark.parametrize("effect_text", ["a\nimport os", "a\rb", "a\x00b", "a b", "a\x0cb", "a\u0085b"])
def test_effect_text_is_one_comment_line(effect_text):
    src = Snippet("t", "destructive", effect_text).assign("result", "None").source()
    assert len(src.split("\n")) == 4  # header, effect, body, trailing empty
    assert src.splitlines().__len__() == 3
    tree = ast.parse(src)
    assert len(tree.body) == 1


def test_destructive_needs_effect_text():
    with pytest.raises(ValueError):
        Snippet("t", "destructive")


@pytest.mark.parametrize("module", ["os", "chemotion_api.elements", "json"])
def test_imports_allowed(module):
    Snippet("t", "read").add_import(module)


@pytest.mark.parametrize("module", ["requests", "os; import sys", "evil", "chemotion_apix", "", "os."])
def test_imports_refused(module):
    with pytest.raises(ValueError):
        Snippet("t", "read").add_import(module)


def test_bad_names_and_lines_refused():
    s = Snippet("t", "read")
    for bad in ("x y", "1x", "class", "x=1;y"):
        with pytest.raises(ValueError):
            s.assign(bad, "1")
    with pytest.raises(ValueError):
        s.add("a\nb")
    with pytest.raises(ValueError):
        s.add_import("json", "a b")
    with pytest.raises(ValueError):
        Snippet("t", "unknown")
    with pytest.raises(ValueError):
        Snippet("bad name", "read")


def test_source_rejects_unparsable_template():
    with pytest.raises(SyntaxError):
        Snippet("t", "read").add("result = (").source()
