"""Shared per-intent lock for DIO outbound mail providers."""
from __future__ import annotations

import fcntl
import functools
import inspect
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

ID_PATTERN = re.compile(r"MAIL-[A-Za-z0-9_-]{4,100}\Z")


@contextmanager
def mail_dispatch_lock(intent_dir, mail_intent_id):
    if not isinstance(mail_intent_id, str) or not ID_PATTERN.fullmatch(mail_intent_id):
        raise ValueError("SEND_AUTHORITY_REFUSED: invalid mail intent ID")

    directory = Path(intent_dir).resolve(strict=True)
    if not directory.is_dir():
        raise ValueError("SEND_AUTHORITY_REFUSED: mail intent directory missing")

    filename = directory / (mail_intent_id + ".lock")
    flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(filename, flags, 0o600)

    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("SEND_AUTHORITY_REFUSED: invalid lock file")
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("SEND_AUTHORITY_REFUSED: insecure mail lock")
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def exclusive_mail_dispatch(function):
    """Hold the shared lock across the entire provider send transaction."""
    signature = inspect.signature(function)

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        bound = signature.bind(*args, **kwargs)
        with mail_dispatch_lock(
            bound.arguments["intent_dir"],
            bound.arguments["mail_intent_id"],
        ):
            return function(*args, **kwargs)

    return wrapper
