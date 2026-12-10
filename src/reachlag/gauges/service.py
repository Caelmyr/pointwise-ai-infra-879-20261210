"""Capture complete paired worksheets and inspect their actual coverage."""
from ._table import MAX_MINUTE, coverage, extent, parse_key, samples
from .contracts import Survey, identifier, number, shape


def decode_sheet(document):
    shape(document, ('survey', 'compare', 'upstream', 'downstream'))
    key = identifier(document['survey'], 'survey')
    first, last = extent(document['compare'])
    stations = [samples(document[name], name) for name in ('upstream', 'downstream')]
    if not all(stations):
        raise ValueError('a worksheet needs both stations')
    return Survey(key, first, last, *stations)


def record_sheet(store, document):
    sheet = decode_sheet(document)
    created = store.store_sheet(sheet)
    return {'survey': sheet.key, 'created': created, 'coverage': sheet_coverage(sheet)}


def sheet_coverage(sheet):
    summary = {}
    for name in ('upstream', 'downstream'):
        readings = getattr(sheet, name)
        minimum, maximum = readings[0].minute, readings[-1].minute
        summary[name] = {
            'first': minimum,
            'last': maximum,
            'recorded': len(readings),
            'compare_spans': coverage(readings, sheet.first, sheet.last),
        }
    return summary


def retrieve(store, query):
    shape(query, ('survey',), ('station', 'first', 'last'))
    sheet = store.get_sheet(parse_key(query))
    station = query.get('station')
    if station is None and not {'first', 'last'}.intersection(query):
        return sheet.as_dict()
    if station not in ('upstream', 'downstream'):
        raise ValueError('select upstream or downstream for minute filtering')
    first = number(query.get('first', 0), 'first', 0, MAX_MINUTE)
    last = number(query.get('last', MAX_MINUTE), 'last', first, MAX_MINUTE)
    readings = [row.pair() for row in getattr(sheet, station) if first <= row.minute <= last]
    return {'survey': sheet.key, 'station': station, 'compare': [sheet.first, sheet.last], 'readings': readings}


def station_audit(store, payload):
    """Identify missing readings and the largest physical step across consecutive minutes."""
    shape(payload, ('survey', 'station'))
    sheet = store.get_sheet(parse_key(payload))
    station = payload['station']
    if station not in ('upstream', 'downstream'):
        raise ValueError('station must be upstream or downstream')
    readings = getattr(sheet, station)
    in_scope = [row for row in readings if sheet.first <= row.minute <= sheet.last]
    runs = coverage(in_scope, sheet.first, sheet.last)
    uncovered = []
    cursor = sheet.first
    for start, stop in runs:
        if cursor < start:
            uncovered.append([cursor, start])
        cursor = stop
    if cursor <= sheet.last:
        uncovered.append([cursor, sheet.last + 1])
    steps = []
    for first, second in zip(in_scope, in_scope[1:]):
        if second.minute == first.minute + 1:
            steps.append({'from': first.minute, 'to': second.minute, 'change': second.height - first.height})
    largest = max(steps, key=lambda item: abs(item['change']), default=None)
    return {
        'survey': sheet.key,
        'station': station,
        'missing_ranges': uncovered,
        'measured_ranges': runs,
        'largest_step': largest,
        'observed_levels': len(in_scope),
        'requested_minutes': sheet.last - sheet.first + 1,
    }
