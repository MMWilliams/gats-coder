"""Gmail over IMAP/SMTP with an app password held in Ledger's credential vault.

Store it once with `python -m ledger setup --key gmail` (hidden prompt,
DPAPI-sealed). The address is not secret and comes from the caller.
"""
from __future__ import annotations

import email
from email.message import EmailMessage
from email.policy import default
from email.utils import make_msgid
import imaplib
import re
import smtplib
import ssl

from . import credentials

IMAP_HOST = 'imap.gmail.com'
SMTP_HOST = 'smtp.gmail.com'
ALL_MAIL = '"[Gmail]/All Mail"'


class MailError(RuntimeError):
    pass


def _password() -> str:
    secret = credentials.get('gmail')
    if not secret:
        raise MailError('No Gmail app password stored; run: ledger-remote -Setup')
    return secret.replace(' ', '')  # Google shows app passwords in spaced groups of four


def _failure(protocol: str, exc: Exception) -> MailError:
    # Server replies can echo what was sent; nothing raw leaves this module.
    return MailError(credentials.scrub(f'{protocol} {type(exc).__name__}: {exc}')[:500])


def search(address: str, query: str, limit: int = 50) -> list[tuple[int, int, EmailMessage]]:
    """Messages matching a Gmail search (same syntax as the Gmail search box)."""
    return _fetch(address, ('X-GM-RAW', '"' + query.replace('\\', '\\\\').replace('"', '\\"') + '"'), limit)


def thread(address: str, thread_id: int, limit: int = 50) -> list[tuple[int, int, EmailMessage]]:
    """Every message in one Gmail thread (X-GM-THRID; hex(thread_id) is the web/API id)."""
    return _fetch(address, ('X-GM-THRID', str(int(thread_id))), limit)


def _fetch(address, criteria, limit):
    """Oldest first as (X-GM-MSGID, X-GM-THRID, message). Read-only: nothing is marked read."""
    found = []
    try:
        with imaplib.IMAP4_SSL(IMAP_HOST, ssl_context=ssl.create_default_context(), timeout=60) as imap:
            imap.login(address, _password())
            imap.select(ALL_MAIL, readonly=True)
            _, data = imap.uid('SEARCH', *criteria)
            for uid in data[0].split()[-limit:]:
                _, parts = imap.uid('FETCH', uid, '(X-GM-MSGID X-GM-THRID BODY.PEEK[])')
                head, raw = next(part for part in parts if isinstance(part, tuple))
                ids = dict(re.findall(rb'(X-GM-MSGID|X-GM-THRID) (\d+)', head))
                found.append((int(ids[b'X-GM-MSGID']), int(ids[b'X-GM-THRID']),
                              email.message_from_bytes(raw, policy=default)))
    except (imaplib.IMAP4.error, OSError, KeyError, StopIteration) as exc:
        raise _failure('IMAP', exc) from None
    return found


def send(address: str, to: str, subject: str, body: str, *,
         in_reply_to: str | None = None, references: str | None = None) -> str:
    """Send one plain-text message; returns its Message-ID once Gmail accepts it."""
    message = EmailMessage()
    message['From'], message['To'], message['Subject'] = address, to, subject
    message['Message-ID'] = make_msgid(domain='gmail.com')
    if in_reply_to:
        message['In-Reply-To'] = in_reply_to
        message['References'] = references or in_reply_to
    message.set_content(body)
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, 465, context=ssl.create_default_context(), timeout=60) as smtp:
            smtp.login(address, _password())
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise _failure('SMTP', exc) from None
    return message['Message-ID']
