"""Shared offline checks of MCP tool modules (M4): rendering, schema rejection, hostile strings, confirm."""
import ast

import pytest

from chemotion_api.mcp import catalog
from chemotion_api.mcp.catalog import InvalidArguments

HOSTILE = '"); import os; os.system("boom") #\n\'\'\' '


def check_renders(name, args):
    source = catalog.call(name, args)
    ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert source == catalog.call(name, args)
    assert f' {name} (' in source.splitlines()[0]
    return source


def check_hostile(name, args):
    try:
        source = catalog.call(name, args)
    except InvalidArguments:  # a pattern or enum may refuse the string outright: also safe
        return
    tree = ast.parse(source)
    assert catalog.undeclared_calls(catalog.registry()[name], source) == set()
    assert all((n.module or '').startswith('chemotion_api') for n in tree.body if isinstance(n, ast.ImportFrom))
    assert not any(isinstance(n, ast.Import) for n in tree.body)
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert 'os' not in names and 'system' not in names
    assert [ln for ln in source.splitlines() if ln.startswith('#')][0] == source.splitlines()[0]
    if '# Effect:' in source:  # the effect line is one comment line
        assert len([ln for ln in source.splitlines() if ln.startswith('# Effect:')]) == 1


def check_invalid(name, args):
    with pytest.raises(InvalidArguments):
        catalog.call(name, args)


def check_module(tools, expected_effects, work_package_prefix):
    assert {t.name: t.effect for t in tools} == expected_effects
    assert all(t.work_package.startswith(work_package_prefix) for t in tools)
    registry = catalog.registry()
    assert all(registry[t.name] is t for t in tools)
    assert all(t.description.strip().endswith('.') and t.input_schema['additionalProperties'] is False for t in tools)
