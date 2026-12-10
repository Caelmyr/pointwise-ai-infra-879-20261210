"""Exclusive notebook writes use a stable sidecar lock and atomic replacement."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .contracts import NotebookFormat, assert_format, empty_document, encode


@contextmanager
def write_lock(path):
    lock_file = path.with_name(path.name + '.lock')
    with lock_file.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def read_notebook(path):
    try:
        text = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return empty_document()
    except UnicodeError as failure:
        raise NotebookFormat('cannot decode warning notebook') from failure
    try:
        return assert_format(json.loads(text))
    except (json.JSONDecodeError, UnicodeError) as failure:
        raise NotebookFormat('cannot decode warning notebook') from failure


def publish(path, document):
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix='lag-', mode='w', encoding='utf-8', delete=False) as file:
            temporary = Path(file.name)
            file.write(encode(document) + '\n')
            file.flush()
            os.fsync(file.fileno())
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
