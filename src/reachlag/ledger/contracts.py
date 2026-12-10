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


TABLES = ('worksheets', 'intake', 'comparisons', 'reservations', 'handover', 'received')

FORMAT = 'reachlag-notebook-2'
LEGACY_FORMAT = 'reachlag-notebook-1'


def empty_document():
    return {'format': FORMAT, **{name: {} for name in TABLES}}


def assert_format(document):
    if not isinstance(document, dict) or document.get('format') not in (LEGACY_FORMAT, FORMAT):
        raise NotebookFormat('unknown warning notebook format')
    required_sections = set(TABLES)
    if document['format'] == LEGACY_FORMAT:
        required_sections.discard('intake')
    if set(document) != {*required_sections, 'format'}:
        raise NotebookFormat('invalid warning notebook structure')
    if document['format'] == LEGACY_FORMAT:
        document['format'] = FORMAT
        document['intake'] = {}
    for section in TABLES:
        if not isinstance(document[section], dict):
            raise NotebookFormat(f'invalid notebook section {section}')
    return document
