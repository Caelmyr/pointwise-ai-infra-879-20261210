"""Read a complete station export, preserving absolute clock coordinates."""
from .contracts import Sample, identifier, number


MAX_MINUTE = 9_999_999
MAX_HEIGHT = 500_000


def samples(records, station):
    if not isinstance(records, list) or len(records) > 30_000:
        raise ValueError(f'{station} readings must be an array of at most 30000 pairs')
    accepted = {}
    for pair in records:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f'{station} reading must be a minute and a level')
        minute = number(pair[0], 'minute', 0, MAX_MINUTE)
        height = number(pair[1], 'height change', -MAX_HEIGHT, MAX_HEIGHT)
        if minute in accepted:
            raise ValueError(f'{station} repeats absolute minute {minute}')
        accepted[minute] = height
    return tuple(Sample(minute, height) for minute, height in sorted(accepted.items()))


def extent(bounds):
    if not isinstance(bounds, list) or len(bounds) != 2:
        raise ValueError('compare must contain the first and last minute (inclusive)')
    first = number(bounds[0], 'first minute', 0, MAX_MINUTE)
    end = number(bounds[1], 'last minute', first, MAX_MINUTE)
    if end - first > 20_000:
        raise ValueError('comparison exceeds the station worksheet limit')
    return first, end


def coverage(readings, start, stop):
    present = [reading.minute for reading in readings if start <= reading.minute <= stop]
    runs = []
    for minute in present:
        if runs and runs[-1][1] == minute:
            runs[-1][1] += 1
        else:
            runs.append([minute, minute + 1])
    return runs


def parse_key(query):
    return identifier(query.get('survey'), 'survey')
