"""Absolute minutes and the measured steps in a water-level survey."""
from dataclasses import dataclass
import re


def identifier(text, item):
    if not isinstance(text, str) or re.fullmatch(r'[a-z][a-z0-9_-]{0,59}', text) is None:
        raise ValueError(f'invalid {item}')
    return text


def number(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer from {low} through {high}')
    return value


def shape(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError('expected an object')
    missing = set(required).difference(obj)
    other = set(obj).difference(required).difference(optional)
    if missing or other:
        raise ValueError(f'missing {sorted(missing)}, unexpected {sorted(other)}')


@dataclass(frozen=True)
class Sample:
    minute: int
    height: int

    def pair(self):
        return [self.minute, self.height]


@dataclass(frozen=True)
class Survey:
    key: str
    first: int
    last: int
    upstream: tuple[Sample, ...]
    downstream: tuple[Sample, ...]

    def as_dict(self):
        return {
            'survey': self.key,
            'compare': [self.first, self.last],
            'upstream': [sample.pair() for sample in self.upstream],
            'downstream': [sample.pair() for sample in self.downstream],
        }
