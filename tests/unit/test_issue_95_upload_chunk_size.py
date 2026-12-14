"""Issue #95: files were uploaded in chunks of 5,000 bytes, one request each, so a 16.8 MB file
took 3,367 requests. The ELN web interface (v4.0.2, ``AttachmentFetcher.uploadFile``) sends
chunks of 100 MiB. The size can be set per connection, and a server or proxy that refuses a large
chunk (``413``) still gets the file, in smaller chunks."""
import hashlib
from types import SimpleNamespace

import pytest
import requests

from chemotion_api import Instance
from chemotion_api.connection import Connection
from chemotion_api.elements import analyses_manager
from chemotion_api.elements.analyses_manager import AnalysesManager


def _response(status, text=''):
    res = requests.Response()
    res.status_code = status
    res._content = text.encode()
    res.request = requests.Request(method='POST', url='https://eln.example.org/api/v1/x').prepare()
    res.url = 'https://eln.example.org/api/v1/x'
    return res


class _Server:
    """Records the chunks; refuses a chunk larger than ``limit`` with 413, as nginx does."""

    def __init__(self, limit=None, chunk_size=None):
        self.limit = limit
        self.chunks: list[tuple[int, bytes]] = []
        self.refused = 0
        self.completed: dict | None = None
        self.upload_chunk_size = chunk_size

    def post(self, url, data=None, files=None, **kwargs):
        if url.endswith('upload_chunk_complete'):
            self.completed = data
            return _response(200, '{"ok": true}')
        body = files['file'][1]
        if self.limit is not None and len(body) > self.limit:
            self.refused += 1
            return _response(413, '<html>413 Request Entity Too Large</html>')
        self.chunks.append((data['counter'], body))
        return _response(200, 'true')

    def stored(self) -> bytes:
        return b''.join(body for _, body in sorted(self.chunks))


def _file(tmp_path, size):
    path = tmp_path / 'raw.zip'
    content = bytes(i % 251 for i in range(size))
    path.write_bytes(content)
    return path, content


def test_a_file_of_a_few_megabytes_goes_in_one_request(tmp_path):
    path, content = _file(tmp_path, 3 * 1024 * 1024)
    server = _Server()
    AnalysesManager.upload_file(server, str(path), 'key-1')
    assert len(server.chunks) == 1
    assert server.stored() == content
    assert server.completed['checksum'] == hashlib.md5(content).hexdigest()


def test_the_default_chunk_is_the_web_interfaces_100_mib():
    assert analyses_manager.MAX_UPLOAD_SIZE == 100 * 1024 * 1024


def test_the_connection_sets_the_chunk_size(tmp_path):
    path, content = _file(tmp_path, 25_000)
    server = _Server(chunk_size=10_000)
    AnalysesManager.upload_file(server, str(path), 'key-1')
    assert [len(body) for _, body in server.chunks] == [10_000, 10_000, 5_000]
    assert [counter for counter, _ in server.chunks] == [0, 1, 2]
    assert server.stored() == content
    assert server.completed['checksum'] == hashlib.md5(content).hexdigest()


def test_the_module_setting_still_applies_without_a_connection_setting(tmp_path, monkeypatch):
    """The workaround in the issue set ``MAX_UPLOAD_SIZE``; scripts doing so keep working."""
    monkeypatch.setattr(analyses_manager, 'MAX_UPLOAD_SIZE', 8_000)
    path, _ = _file(tmp_path, 20_000)
    server = _Server()
    AnalysesManager.upload_file(server, str(path), 'key-1')
    assert [len(body) for _, body in server.chunks] == [8_000, 8_000, 4_000]


def test_a_server_with_a_body_limit_gets_the_file_in_smaller_chunks(tmp_path):
    """A proxy with nginx's default ``client_max_body_size 1m`` took the old 5 kB chunks; it must
    still get the file, intact and in order."""
    path, content = _file(tmp_path, 3 * 1024 * 1024)
    server = _Server(limit=1024 * 1024, chunk_size=None)
    AnalysesManager.upload_file(server, str(path), 'key-1')
    assert server.refused == 1                                  # 3 MiB refused, 314,572 bytes taken
    assert all(len(body) <= 1024 * 1024 for _, body in server.chunks)
    assert [counter for counter, _ in server.chunks] == list(range(len(server.chunks)))
    assert server.stored() == content
    assert server.completed['checksum'] == hashlib.md5(content).hexdigest()
    assert server.upload_chunk_size == 3 * 1024 * 1024 // 10   # kept for the next upload


def test_the_fallback_stops_at_the_old_chunk_size(tmp_path):
    path, _ = _file(tmp_path, 60_000)
    server = _Server(limit=1_000)                               # takes nothing the client sends
    with pytest.raises(ConnectionError, match='413'):
        AnalysesManager.upload_file(server, str(path), 'key-1')
    assert server.refused == 3                                  # 60,000, 6,000, then 5,000 bytes
    assert server.completed is None


def test_a_413_on_a_small_file_is_reported(tmp_path):
    path, _ = _file(tmp_path, 10)
    server = _Server(limit=5)
    with pytest.raises(ConnectionError, match='413'):
        AnalysesManager.upload_file(server, str(path), 'key-1')
    assert server.refused == 1


def test_an_empty_file_sends_no_chunk(tmp_path):
    path, _ = _file(tmp_path, 0)
    server = _Server()
    AnalysesManager.upload_file(server, str(path), 'key-1')
    assert server.chunks == []
    assert server.completed['checksum'] == hashlib.md5(b'').hexdigest()


def test_other_failures_are_not_retried(tmp_path):
    path, _ = _file(tmp_path, 20_000)
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        return _response(500, 'boom')
    with pytest.raises(ConnectionError, match='500'):
        AnalysesManager.upload_file(SimpleNamespace(post=post), str(path), 'key-1')
    assert len(calls) == 1


def test_connection_and_instance_take_the_chunk_size():
    assert Connection('http://eln.example.org').upload_chunk_size is None
    assert Connection('http://eln.example.org', upload_chunk_size=1024).upload_chunk_size == 1024
    assert Instance('http://eln.example.org', upload_chunk_size=2048)._con.upload_chunk_size == 2048
    con = Connection('http://eln.example.org', upload_chunk_size=1024)
    assert Instance(con)._con.upload_chunk_size == 1024                  # kept when not given
    assert Instance(con, upload_chunk_size=4096)._con.upload_chunk_size == 4096


@pytest.mark.parametrize('size', [0, -1, 1.5, '1024', True])
def test_an_invalid_chunk_size_is_refused(size):
    with pytest.raises(ValueError, match='chunk size'):
        Connection('http://eln.example.org', upload_chunk_size=size)
