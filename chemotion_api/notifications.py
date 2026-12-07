"""Waiting for the server's background-job notifications (``/api/v1/messages/list``).

Several ELN actions — collection export and import, sample import, reports — run as background
jobs. The API answers right away without saying which job it started, and reports the outcome later
as a notification message to the user. These helpers find that message: remember the notifications
that exist before the request, then poll for a new one on the job's channel.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import urlparse

from chemotion_api.connection import Connection, request_error


def notifications(session: Connection, subjects: Iterable[str]) -> list[dict[str, Any]]:
    """Your notifications on the given channel subjects, acknowledged ones included, oldest first."""
    wanted = set(subjects)
    res = session.get('/api/v1/messages/list', params={'is_ack': 9})
    if res.status_code != 200:
        raise request_error(res, 'loading your notifications')
    return [m for m in res.json().get('messages') or [] if subject_of(m) in wanted]


def subject_of(message: dict[str, Any]) -> str | None:
    return (message.get('content') or {}).get('channel_subject') or message.get('subject')


def notification_ids(session: Connection, subjects: Iterable[str]) -> set[int]:
    """The ids of the notifications that exist now, to pass to :func:`wait_for_notification`."""
    return {m['id'] for m in notifications(session, subjects)}


def wait_for_notification(session: Connection, subjects: Iterable[str], seen: set[int], what: str,
                          match: Callable[[dict[str, Any]], bool] = lambda m: True,
                          timeout: float = 300, poll_interval: float = 2) -> dict[str, Any]:
    """Poll until a notification on ``subjects`` that is not in ``seen`` and passes ``match`` arrives.

    :param what: the job, for the timeout message (e.g. ``'The export of "Project A"'``).
    :raises TimeoutError: when nothing arrives within ``timeout`` seconds (the job may still run).
        It quotes any new notification on the channel that did not match, because a change in the
        server's wording looks exactly like a job that never finished.
    """
    subjects = tuple(subjects)
    deadline = time.monotonic() + timeout
    unmatched: dict[int, str] = {}
    while True:
        for message in notifications(session, subjects):
            if message['id'] in seen:
                continue
            if match(message):
                return message
            unmatched[message['id']] = message_text(message)
        if time.monotonic() >= deadline:
            hint = ''
            if unmatched:
                quoted = '; '.join(repr(t) for t in list(unmatched.values())[:3])
                hint = (f' {len(unmatched)} other notification(s) arrived on this channel, none '
                        f'about this job: {quoted}. If one of them is, the server\'s wording has '
                        'changed; please open an issue.')
            raise TimeoutError(f'{what} did not report back within {timeout} s; '
                               f'it may still be running on the server.{hint}')
        time.sleep(poll_interval)


def message_text(message: dict[str, Any]) -> str:
    """The human-readable text of a notification."""
    content = message.get('content') or {}
    return str(content.get('data') or '') if isinstance(content, dict) else str(content)


def server_path(url: str) -> str:
    """The path (and query) of a link in a notification.

    The server builds links from its configured root URL, which is often not the address the client
    reaches it by (``http://0.0.0.0:3000/zip/…`` in containers), so only the path is used.
    """
    parsed = urlparse(url)
    return parsed.path + (f'?{parsed.query}' if parsed.query else '')


#: What :func:`list_messages` accepts as ``is_ack``: unread, read, archived, all.
ACK_STATES = {'unread': 0, 'read': 1, 'archived': 2, 'all': 9}


def list_messages(session: Connection, is_ack: int = 0) -> list[dict[str, Any]]:
    """Your notifications in one state, newest first (``GET /api/v1/messages/list``).

    :param is_ack: ``0`` unread, ``1`` read, ``2`` archived, ``9`` all (see :data:`ACK_STATES`).
    :return: rows with ``id`` (the one :func:`acknowledge` takes), ``message_id``, ``subject``,
        ``content`` (``{'data': text, ...}``), ``channel_type``, ``sender_id``, ``sender_name``,
        ``receiver_id``, ``is_ack``, ``created_at``, ``updated_at``.

    Side effect on the server: listing marks the notifications of channel type 5 and the ones the ELN
    flags ``silent`` as read. They are still returned here as they were before (unread).
    """
    if is_ack not in (0, 1, 2, 9):
        raise ValueError('is_ack is 0 (unread), 1 (read), 2 (archived) or 9 (all).')
    res = session.get('/api/v1/messages/list', params={'is_ack': is_ack})
    if res.status_code != 200:
        raise request_error(res, 'loading your notifications')
    return sorted(res.json().get('messages') or [], key=lambda m: m['id'], reverse=True)


def channels(session: Connection) -> list[dict[str, Any]]:
    """The channels you can subscribe to, with whether you are subscribed.

    Rows are ``{'id', 'subject', 'msg_template', 'subscribed'}``. ``subscribed`` is ``True`` or
    ``False`` from ``GET /api/v1/messages/channels_user``. ELN 4.0.2 answers that route with a
    server error (a database query on a column that does not exist); the list then comes from
    ``GET /api/v1/messages/channels?channel_type=8`` and ``subscribed`` is ``None`` (unknown).
    """
    res = session.get('/api/v1/messages/channels_user')
    if res.status_code == 200:
        return [{'id': c['id'], 'subject': c.get('subject'), 'msg_template': c.get('msg_template'),
                 'subscribed': c.get('user_id') is not None} for c in res.json().get('channels') or []]
    if res.status_code < 500:
        raise request_error(res, 'loading the notification channels')
    res = session.get('/api/v1/messages/channels', params={'channel_type': 8})
    if res.status_code != 200:
        raise request_error(res, 'loading the notification channels')
    return [{'id': c['id'], 'subject': c.get('subject'), 'msg_template': c.get('msg_template'),
             'subscribed': None} for c in res.json().get('channels') or []]


def acknowledge(session: Connection, ids: Iterable[int], archive: bool = False) -> list[dict[str, Any]]:
    """Mark notifications as read, or archive them (``PUT /api/v1/messages/ack``).

    :param ids: notification ids (``id`` of the rows of :func:`list_messages`).
    :param archive: archive them (``is_ack`` 2) instead of marking them read (1).
    :return: the changed notifications ``{'id', 'is_ack', 'message_id', 'user_id', ...}``.
    :raises LookupError: naming the ids that are not yours; the ELN skips them without a message and
        the others are changed.
    """
    wanted = list(dict.fromkeys(ids))
    if not wanted:
        raise ValueError('Give at least one notification id.')
    res = session.put('/api/v1/messages/ack', data={'ids': wanted, 'archive': bool(archive)})
    if res.status_code not in (200, 201):
        raise request_error(res, 'acknowledging notifications')
    done = res.json().get('ack') or []
    missing = [i for i in wanted if i not in {m['id'] for m in done}]
    if missing:
        raise LookupError(f'Notification(s) {missing} are not yours or do not exist; the others were changed.')
    return done


def set_subscription(session: Connection, channel_id: int, subscribe: bool) -> dict[str, Any]:
    """Subscribe to a notification channel or leave it (``POST /api/v1/messages/subscribe``).

    :return: ``{'channel_id', 'subscribed'}``.
    :raises ChemotionServerError: if you already are subscribed (or are not, when leaving): the ELN
        has no check for it and answers with a server error.
    """
    hint = 'it may already be subscribed' if subscribe else 'it may not be subscribed'
    res = session.post('/api/v1/messages/subscribe', data={'channel_id': channel_id, 'subscribe': bool(subscribe)})
    if res.status_code not in (200, 201):
        raise request_error(res, f'{"subscribing to" if subscribe else "leaving"} channel {channel_id} ({hint})')
    return {'channel_id': channel_id, 'subscribed': bool(subscribe)}
