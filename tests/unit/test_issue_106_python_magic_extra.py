"""Issue #106: python-magic is an optional extra (``chemotion-api[magic]``), not a dependency.

Since #99 an upload's type is guessed from the file extension, and python-magic is used only with
``CHEMOTION_API_LIBMAGIC=1``. Asking for it without having it installed raises an error that says
how to install it, rather than silently using the extension.
"""
import pathlib
import sys
import tomllib

import pytest

from chemotion_api.elements.attachments import Attachments
from chemotion_api.utils import LIBMAGIC_ENV, guess_mime_type

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _requirement_names(requirements):
    return [r.split('>')[0].split('<')[0].split('=')[0].split('[')[0].strip() for r in requirements]


def test_python_magic_is_an_optional_extra():
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']
    assert 'python-magic' not in _requirement_names(project['dependencies'])
    assert _requirement_names(project['optional-dependencies']['magic']) == ['python-magic']


def test_the_lock_installs_python_magic_only_with_the_extra():
    lock = tomllib.loads((ROOT / 'uv.lock').read_text())
    package = next(p for p in lock['package'] if p['name'] == 'chemotion-api')
    assert 'python-magic' not in [d['name'] for d in package['dependencies']]
    assert [d['name'] for d in package['optional-dependencies']['magic']] == ['python-magic']


def test_asking_for_libmagic_without_python_magic_says_how_to_install_it(monkeypatch, tmp_path):
    monkeypatch.setenv(LIBMAGIC_ENV, '1')
    monkeypatch.setitem(sys.modules, 'magic', None)       # `import magic` raises ModuleNotFoundError
    f = tmp_path / 'notes.txt'
    f.write_text('x')
    with pytest.raises(ImportError, match=r"chemotion-api\[magic\]") as err:
        guess_mime_type(str(f))
    assert LIBMAGIC_ENV in str(err.value)


def test_the_error_comes_before_the_file_is_added(monkeypatch, tmp_path):
    """Adding a file reads its type, so nothing is queued for upload with a wrong one."""
    monkeypatch.setenv(LIBMAGIC_ENV, '1')
    monkeypatch.setitem(sys.modules, 'magic', None)
    f = tmp_path / 'notes.txt'
    f.write_text('x')
    attachments = Attachments(None, [])
    with pytest.raises(ImportError, match='python-magic'):
        attachments.add_file(str(f))
    assert attachments.attachment_data == []


@pytest.mark.parametrize('value', [None, '0', ''])
def test_without_the_variable_python_magic_is_not_needed(monkeypatch, tmp_path, value):
    """Unchanged: the default needs no python-magic at all."""
    if value is None:
        monkeypatch.delenv(LIBMAGIC_ENV, raising=False)
    else:
        monkeypatch.setenv(LIBMAGIC_ENV, value)
    monkeypatch.setitem(sys.modules, 'magic', None)
    f = tmp_path / 'notes.txt'
    f.write_text('x')
    assert guess_mime_type(str(f)) == 'text/plain'


def test_an_import_error_inside_python_magic_is_not_reported_as_it_missing(monkeypatch, tmp_path):
    """Unchanged: python-magic present but without libmagic still falls back to the extension."""
    monkeypatch.setenv(LIBMAGIC_ENV, '1')
    real_import = __import__

    def fake_import(name, *args, **kwargs):
        if name == 'magic':
            raise ImportError('failed to find libmagic.  Check your installation')
        return real_import(name, *args, **kwargs)
    monkeypatch.delitem(sys.modules, 'magic', raising=False)
    monkeypatch.setattr('builtins.__import__', fake_import)
    f = tmp_path / 'notes.txt'
    f.write_text('x')
    assert guess_mime_type(str(f)) == 'text/plain'
