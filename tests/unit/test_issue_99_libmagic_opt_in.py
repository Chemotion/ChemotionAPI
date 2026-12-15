"""Issue #99: on Windows, ``import magic`` could hang (python-magic loads libmagic and its database
at import time), so the fallback for a failing import (issue #24) was never reached and the first
upload hung. The type of an upload is now guessed from the extension, as the web interface does;
the ELN determines the stored type itself. python-magic is used only when asked for."""
import sys
import types

import pytest

from chemotion_api.utils import guess_mime_type

LIBMAGIC_ENV = "CHEMOTION_API_LIBMAGIC"


class _FakeMagic(types.ModuleType):
    """Stands in for python-magic and records whether it was used."""

    def __init__(self):
        super().__init__('magic')
        self.used = 0
        fake = self

        class Magic:
            def __init__(self, mime=False):
                fake.used += 1

            def from_file(self, path):
                return 'application/x-from-libmagic'
        self.Magic = Magic


@pytest.fixture
def fake_magic(monkeypatch):
    module = _FakeMagic()
    monkeypatch.setitem(sys.modules, 'magic', module)
    return module


def test_python_magic_is_not_used_by_default(fake_magic, monkeypatch, tmp_path):
    monkeypatch.delenv(LIBMAGIC_ENV, raising=False)
    f = tmp_path / 'cv.txt'
    f.write_text('E/V;I/A\n')
    assert guess_mime_type(str(f)) == 'text/plain'
    assert fake_magic.used == 0


def test_python_magic_is_not_even_imported_by_default(monkeypatch, tmp_path):
    """The hang was in the import itself, so the import must not happen."""
    monkeypatch.delenv(LIBMAGIC_ENV, raising=False)
    imported = []

    class Finder:
        def find_spec(self, name, path=None, target=None):
            if name == 'magic':
                imported.append(name)
            return None
    monkeypatch.delitem(sys.modules, 'magic', raising=False)
    monkeypatch.setattr(sys, 'meta_path', [Finder(), *sys.meta_path])
    f = tmp_path / 'raw.zip'
    f.write_bytes(b'PK\x03\x04')
    assert guess_mime_type(str(f)) == 'application/zip'
    assert imported == []


@pytest.mark.parametrize('name, expected', [('data.unknownext', 'application/octet-stream'),
                                            ('image.png', 'image/png'),
                                            ('report.pdf', 'application/pdf')])
def test_the_type_comes_from_the_extension(monkeypatch, tmp_path, name, expected):
    monkeypatch.delenv(LIBMAGIC_ENV, raising=False)
    f = tmp_path / name
    f.write_bytes(b'\x00')
    assert guess_mime_type(str(f)) == expected


def test_python_magic_is_used_when_asked_for(fake_magic, monkeypatch, tmp_path):
    monkeypatch.setenv(LIBMAGIC_ENV, '1')
    f = tmp_path / 'cv.txt'
    f.write_text('x')
    assert guess_mime_type(str(f)) == 'application/x-from-libmagic'
    assert fake_magic.used == 1


def test_asked_for_but_libmagic_unavailable_falls_back_to_the_extension(fake_magic, monkeypatch, tmp_path):
    """python-magic is installed but cannot load the native libmagic. (Without python-magic at all
    the request raises; see test_issue_106_python_magic_extra.py.)"""
    monkeypatch.setenv(LIBMAGIC_ENV, '1')

    def no_libmagic(mime=False):
        raise ImportError('failed to find libmagic.  Check your installation')
    fake_magic.Magic = no_libmagic
    f = tmp_path / 'notes.txt'
    f.write_text('x')
    assert guess_mime_type(str(f)) == 'text/plain'
