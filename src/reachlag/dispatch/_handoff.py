"""Translate predicted windows to a durable version of the gate instructions."""
from hashlib import sha256
from hmac import compare_digest
import json
import re

from ..gauges.service import MAX_MINUTE
from ..gauges.contracts import identifier, number, shape
from .contracts import Acceptance


def instructions(periods):
    for start, stop in periods:
        yield start, 'retain'
        yield stop, 'release'


def checksum(document):
    canonical = json.dumps(document, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return sha256(canonical.encode('utf-8')).hexdigest()


def envelope(assignment):
    body = assignment.document()
    return {**body, 'digest': checksum(body)}


def acceptance(payload):
    shape(payload, ('assignment', 'operator', 'observed_minute', 'digest'))
    digest = payload['digest']
    if not isinstance(digest, str) or re.fullmatch('[a-f0-9]{64}', digest) is None:
        raise ValueError('digest must be a lowercase SHA-256')
    return Acceptance(identifier(payload['operator'], 'operator'), number(payload['observed_minute'], 'observed minute', 0, MAX_MINUTE), digest)


def confirm(delivery, reply):
    original = delivery['digest']
    fresh = {name: value for name, value in delivery.items() if name != 'digest'}
    if not compare_digest(checksum(fresh), original) or not compare_digest(reply.digest, original):
        raise ValueError('gate receipt does not match the issued instructions')
    deadline = delivery['instructions'][0]['minute']
    if reply.observed > deadline:
        raise ValueError(f'acknowledgment missed gate entry minute {deadline}')
