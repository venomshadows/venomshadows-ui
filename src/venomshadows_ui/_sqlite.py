"""Private SQLite files and short-lived transactional connections."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


def initialize(path):
    Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        os.close(fd)
    with connection(path) as db:
        db.execute('PRAGMA journal_mode=WAL')


@contextmanager
def connection(path):
    db = sqlite3.connect(path, timeout=10)
    try:
        with db:
            yield db
    finally:
        db.close()
