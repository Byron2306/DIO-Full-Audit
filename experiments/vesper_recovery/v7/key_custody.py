"""Vesper v7: persistent encryption-key custody.

Isolated staging implementation. No production secret paths.
"""
import os
import stat
from pathlib import Path
from cryptography.fernet import Fernet


class KeyCustodyRefused(Exception):
    pass


def _directory(path):
    if path.is_symlink():
        raise KeyCustodyRefused("symlink directory refused")

    if not path.is_dir():
        path.mkdir(mode=0o700, parents=True, exist_ok=True)

    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise KeyCustodyRefused("key directory permissions too broad")


def load_or_create_key(filename):
    path = Path(filename).absolute()
    _directory(path.parent)

    if path.is_symlink():
        raise KeyCustodyRefused("symlink key refused")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)

    if not path.exists():
        key = Fernet.generate_key()

        try:
            fd = os.open(
                path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL
                | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as f:
                f.write(key)
                f.flush()
                os.fsync(f.fileno())

            # Sync the directory entry too.
            directory_fd = os.open(
                path.parent, os.O_RDONLY | os.O_DIRECTORY
            )
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)

    fd = os.open(path, flags)
    try:
        info = os.fstat(fd)
        mode = stat.S_IMODE(info.st_mode)

        if not stat.S_ISREG(info.st_mode):
            raise KeyCustodyRefused("key must be a regular file")
        if mode != 0o600:
            raise KeyCustodyRefused("key permissions must be 0600")
        if info.st_nlink != 1:
            raise KeyCustodyRefused("hard-linked key refused")

        with os.fdopen(fd, "rb", closefd=False) as f:
            key = f.read(256)
    finally:
        os.close(fd)

    try:
        Fernet(key)
    except (ValueError, TypeError) as exc:
        raise KeyCustodyRefused("invalid stored encryption key") from exc

    return key
