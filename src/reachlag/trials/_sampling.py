"""Generate repeatable minutes and reassemble split source order for baseline comparisons."""
from random import Random

from .contracts import ProbeCase


def workbook(size, seed):
    rng = Random(seed)
    measured = [(index + 10, rng.randrange(-40, 80)) for index in range(size)]
    following = [(minute + 2, height) for minute, height in measured]
    extras = [[11, 0], [size + 12, 0]]
    return ProbeCase(tuple(map(list, measured)), tuple((*extras, *map(list, following))), size)


def split(readings, width):
    return [readings[start:start + width] for start in range(0, len(readings), width)]


def assemble(parts):
    return [row for part in parts for row in part]


def perturb(parts, rng):
    packets = list(parts)
    rng.shuffle(packets)
    return assemble(packets)


def clock_and_unit_transform(sheet, skip, factor):
    transformed = {
        'survey': sheet['survey'],
        'compare': [point + skip for point in sheet['compare']],
    }
    for station in ('upstream', 'downstream'):
        transformed[station] = [[minute + skip, height * factor] for minute, height in sheet[station]]
    return transformed
