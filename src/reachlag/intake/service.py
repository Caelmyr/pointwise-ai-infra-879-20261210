"""Receive independent station batches and assemble them into one worksheet."""
from ..gauges._table import coverage, extent
from ..gauges.contracts import Sample, Survey, identifier, shape
from ..gauges.service import samples, sheet_coverage
from ..ledger.contracts import Collision
from .contracts import Fragment


def decode_fragment(document):
    shape(document, ('survey', 'compare', 'station', 'fragment', 'readings'))
    key = identifier(document['survey'], 'survey')
    station = identifier(document['station'], 'station')
    if station not in ('upstream', 'downstream'):
        raise ValueError('fragment station must be upstream or downstream')
    name = identifier(document['fragment'], 'fragment')
    first, last = extent(document['compare'])
    readings = samples(document['readings'], station)
    if not readings:
        raise ValueError('a fragment needs at least one reading')
    return key, Fragment(station, name, readings), (first, last)


def station_index(intake, station):
    return {minute: height for piece in intake['fragments'] if piece['station'] == station
            for minute, height in piece['readings']}


def check_finished_sheet(store, key, fragment, bounds):
    sheet = store.get_sheet(key)
    if (sheet.first, sheet.last) != bounds:
        raise Collision(f'compare range for survey {key} is already fixed')
    recorded = {sample.minute: sample.height for sample in getattr(sheet, fragment.station)}
    for sample in fragment.readings:
        if recorded.get(sample.minute) != sample.height:
            raise Collision(
                f'{fragment.station} fragment {fragment.fragment} conflicts with the assembled worksheet')
    return False


def intake_fragment(store, payload):
    key, fragment, bounds = decode_fragment(payload)
    if key in store.data['worksheets']:
        created = check_finished_sheet(store, key, fragment, bounds)
    elif not store.has_intake(key):
        store.save_intake(key, {'survey': key, 'compare': list(bounds), 'fragments': [fragment.document()]})
        created = True
    else:
        intake = store.get_intake(key)
        if tuple(intake['compare']) != bounds:
            raise Collision(f'compare range for survey {key} is already fixed')
        existing = next((piece for piece in intake['fragments']
                         if piece['fragment'] == fragment.fragment and piece['station'] == fragment.station), None)
        if existing is not None:
            if existing != fragment.document():
                raise Collision(
                    f'{fragment.station} fragment {fragment.fragment} was already delivered with different readings')
            created = False
        else:
            recorded = station_index(intake, fragment.station)
            for sample in fragment.readings:
                if sample.minute in recorded and recorded[sample.minute] != sample.height:
                    raise Collision(
                        f'{fragment.station} minute {sample.minute} has conflicting redelivered levels')
            intake['fragments'].append(fragment.document())
            store.append_intake(key, intake)
            created = True
    return {'survey': key, 'created': created, 'fragment': fragment.document(),
            'status': intake_status(store, {'survey': key})}


def assembled_sheet(store, key):
    intake = store.get_intake(key)
    first, last = intake['compare']
    stations = []
    for station in ('upstream', 'downstream'):
        merged = station_index(intake, station)
        stations.append(tuple(Sample(minute, height) for minute, height in sorted(merged.items())))
    if not all(stations):
        raise ValueError('a worksheet needs both stations')
    return Survey(key, first, last, *stations), intake


def assemble(store, payload):
    shape(payload, ('survey',))
    key = identifier(payload['survey'], 'survey')
    sheet, intake = assembled_sheet(store, key)
    created = store.store_sheet(sheet)
    return {
        'survey': key,
        'created': created,
        'coverage': sheet_coverage(sheet),
        'fragments': sorted(piece['fragment'] for piece in intake['fragments']),
    }


def measured_ranges(minutes, first, last):
    rows = [Sample(minute, 0) for minute in minutes]
    return coverage(rows, first, last)


def intake_status(store, payload):
    shape(payload, ('survey',))
    key = identifier(payload['survey'], 'survey')
    if key in store.data['worksheets']:
        sheet = store.get_sheet(key)
        bounds = [sheet.first, sheet.last]
        fragments = []
        stations = {}
        for station in ('upstream', 'downstream'):
            readings = getattr(sheet, station)
            stations[station] = {
                'fragments': [],
                'recorded': len(readings),
                'measured_ranges': coverage(readings, bounds[0], bounds[1]),
            }
        return {'survey': key, 'compare': bounds, 'assembled': True,
                'stations': stations, 'fragment_count': 0}
    intake = store.get_intake(key)
    bounds = list(intake['compare'])
    stations = {}
    for station in ('upstream', 'downstream'):
        pieces = [piece for piece in intake['fragments'] if piece['station'] == station]
        present = sorted(station_index(intake, station))
        stations[station] = {
            'fragments': sorted(piece['fragment'] for piece in pieces),
            'recorded': len(present),
            'measured_ranges': measured_ranges(present, bounds[0], bounds[1]),
        }
    return {
        'survey': key,
        'compare': bounds,
        'assembled': False,
        'stations': stations,
        'fragment_count': len(intake['fragments']),
    }
