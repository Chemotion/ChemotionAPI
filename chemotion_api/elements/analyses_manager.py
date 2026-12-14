"""Manage an element's analyses and datasets, including file upload and download."""
import hashlib
import json
import logging
import os
import uuid

from chemotion_api.connection import request_error
from chemotion_api.utils import resource_path

logger = logging.getLogger(__name__)

#: Bytes sent per upload request when the connection sets no ``upload_chunk_size``: 100 MiB, the
#: chunk size of the ELN web interface (``AttachmentFetcher.uploadFile``). It was 5,000 bytes, which
#: took thousands of requests for a file of a few megabytes (issue #95).
MAX_UPLOAD_SIZE = 100 * 1024 * 1024

#: The smallest chunk the client falls back to when the server, or a proxy in front of it, refuses
#: a chunk as too large (``413``). The chunk size of earlier versions, which every server took.
MIN_UPLOAD_SIZE = 5000


def _check_upload_response(res, context: str):
    """Raise if an upload request failed: :class:`PermissionError` on 401, otherwise a
    :class:`~chemotion_api.connection.ChemotionRequestError` (a :class:`ConnectionError`)."""
    if res.status_code == 401:
        raise PermissionError(f'Not allowed to upload the file: 401 -> {res.text} ({context})')
    if res.status_code not in (200, 201):
        raise request_error(res, context)


class AnalysesManager:
    """Helpers to build empty analysis/dataset JSON and to upload dataset files in chunks."""

    @staticmethod
    def build_new_analyses():
        """
        Build a fresh, empty analysis JSON payload with a new UUID.

        :return: A new analysis dict
        """
        json_path = os.path.join(resource_path(__file__), 'empty_elements/analyses.json')
        data = {}
        if os.path.exists(json_path):
            with open(json_path) as f:
                data = json.loads(f.read())
        data['id'] = uuid.uuid4().__str__()
        return data

    @staticmethod
    def build_new_dataset():
        """
        Build a fresh, empty dataset JSON payload with a new UUID.

        :return: A new dataset dict
        """
        json_path = os.path.join(resource_path(__file__), 'empty_elements/dataset.json')
        data = {}
        if os.path.exists(json_path):
            with open(json_path) as f:
                data = json.loads(f.read())
        data['id'] = uuid.uuid4().__str__()
        return data

    @staticmethod
    def upload_file(session, file_path: str, file_uuid: str):
        """
        Upload a file to the server in chunks and finalize it with an MD5 checksum.

        A chunk holds ``session.upload_chunk_size`` bytes, or :data:`MAX_UPLOAD_SIZE` (100 MiB, as
        the web interface) if the connection sets none. If the server or a proxy refuses the first
        chunk as too large (``413``), the chunk is sent again at a tenth of its size, down to
        :data:`MIN_UPLOAD_SIZE`, and the connection keeps the size that was accepted.

        :param session: the connection used to issue the upload requests
        :param file_path: path to the local file to upload
        :param file_uuid: the attachment key/UUID the chunks are uploaded under

        :return: the upload-completion payload (key, filename and checksum)

        :raises PermissionError: if the server rejects a chunk with a 401 status
        :raises ConnectionError: if any chunk or the completion request fails
        """
        chunk_size = getattr(session, 'upload_chunk_size', None) or MAX_UPLOAD_SIZE
        file_name = os.path.basename(file_path)
        key = file_uuid
        counter = 0
        hash_md5 = hashlib.md5()
        with open(file_path, 'rb') as f:
            file_chunk = f.read(chunk_size)
            while file_chunk:
                res = session.post('/api/v1/attachments/upload_chunk', data={'key': key, 'counter': counter},
                                   files={'file': (file_name, file_chunk)})
                if res.status_code == 413 and counter == 0 and len(file_chunk) > MIN_UPLOAD_SIZE:
                    # Every chunk but the last has the same size, so only the first can be too
                    # large, and nothing of the file is stored yet: start again with smaller chunks.
                    chunk_size = max(MIN_UPLOAD_SIZE, len(file_chunk) // 10)
                    logger.warning('The server refused an upload chunk of %d bytes as too large; '
                                   'sending chunks of %d bytes.', len(file_chunk), chunk_size)
                    if hasattr(session, 'upload_chunk_size'):
                        session.upload_chunk_size = chunk_size
                    f.seek(0)
                    file_chunk = f.read(chunk_size)
                    continue
                counter += 1
                _check_upload_response(res, f'uploading chunk {counter} of {file_name!r}')
                hash_md5.update(file_chunk)
                file_chunk = f.read(chunk_size)
        data = {'key': key, 'filename': file_name, 'checksum': hash_md5.hexdigest()}
        res = session.post('/api/v1/attachments/upload_chunk_complete',
                           data=data)
        _check_upload_response(res, f'completing the upload of {file_name!r}')

        return data
