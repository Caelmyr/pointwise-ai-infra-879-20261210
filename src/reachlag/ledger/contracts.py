"""Canonical immutable plans and lookup errors for the warning notebook."""
import json


class Missing(ValueError):
    """The notebook has no record for this operational key."""


class Collision(ValueError):
    """A previously stored operational key was reused for another record."""


class NotebookFormat(ValueError):
    """The persisted notebook failed an integrity check."""


def encode(document):
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


TABLES = ('worksheets', 'comparisons', 'reservations', 'handover', 'received')


def empty_document():
    return {'format': 'reachlag-notebook-1', **{name: {} for name in TABLES}}


def assert_format(document):
    if not isinstance(document, dict) or set(document) != {*TABLES, 'format'}:
        raise NotebookFormat('invalid warning notebook structure')
    if document['format'] != 'reachlag-notebook-1':
        raise NotebookFormat('unknown warning notebook format')
    for section in TABLES:
        if not isinstance(document[section], dict):
            raise NotebookFormat(f'invalid notebook section {section}')
    return document
