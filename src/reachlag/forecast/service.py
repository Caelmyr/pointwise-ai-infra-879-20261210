"""Prepare a shift reservation from a unique supported travel time."""
from ..gauges.contracts import identifier, number, shape
from ._windows import above_threshold, diff, minutes, overlap_minutes, project
from .contracts import Reservation


def choose_window(registry, payload):
    shape(payload, ('reservation', 'run', 'threshold', 'hold_minutes', 'readings'))
    run = identifier(payload['run'], 'run')
    reservation = identifier(payload['reservation'], 'reservation')
    fit = registry.get_fit(run)
    if len(fit['winners']) != 1:
        raise ValueError('reservation requires a unique supported travel time')
    threshold = number(payload['threshold'], 'threshold', 1, 500_000)
    hold = number(payload['hold_minutes'], 'hold length', 1, 60)
    peaks = above_threshold(payload['readings'], threshold)
    if any(minute <= fit['compare'][1] for minute, _ in peaks):
        raise ValueError('forecast peak overlaps the training interval')
    lag, = fit['winners']
    return Reservation(reservation, run, fit['fingerprint'], fit['survey'], lag, threshold, hold, peaks, project(peaks, lag, hold))


def reserve(registry, payload):
    decision = choose_window(registry, payload)
    return {**decision.document(), 'created': registry.save_reservation(decision)}


def simulate(registry, payload):
    outcome = choose_window(registry, payload).document()
    return {**outcome, 'occupied_minutes': minutes(outcome['periods'])}


def compare_reservations(registry, payload):
    shape(payload, ('previous', 'proposed'))
    keys = [identifier(payload[key], 'reservation') for key in ('previous', 'proposed')]
    previous, proposed = [registry.get_reservation(key) for key in keys]
    if previous['survey'] != proposed['survey']:
        raise ValueError('cannot compare reservations from different gauging reaches')
    released = diff(previous['periods'], proposed['periods'])
    added = diff(proposed['periods'], previous['periods'])
    return {
        'survey': previous['survey'],
        'releases': released,
        'extra_capacity_periods': added,
        'minutes_delta': minutes(added) - minutes(released),
        'unchanged_minutes': overlap_minutes(previous["periods"], proposed["periods"]),
    }


def planned_range(registry, payload):
    """Read occupied and free portions of a range from a particular reservation."""
    shape(payload, ('reservation', 'start', 'end'))
    key = identifier(payload['reservation'], 'reservation')
    start = number(payload['start'], 'start', 0, 10_000_180)
    end = number(payload['end'], 'end', start + 1, 10_000_181)
    history = registry.get_reservation(key)
    selected = []
    for left, right in history['periods']:
        first, stop = max(start, left), min(end, right)
        if first < stop:
            selected.append([first, stop])
    uncovered = diff([(start, end)], selected)
    return {
        'reservation': key,
        'range': [start, end],
        'occupation': selected,
        'free': uncovered,
        'occupied_minutes': minutes(selected),
        'free_minutes': minutes(uncovered),
    }


def peak_audit(registry, payload):
    shape(payload, ('reservation',))
    key = identifier(payload['reservation'], 'reservation')
    entry = registry.get_reservation(key)
    physical = []
    for minute, height in entry['peaks']:
        arrival = minute + entry['lag']
        release = arrival + entry['hold_minutes']
        for region, (first, end) in enumerate(entry['periods']):
            if first <= arrival and release <= end:
                physical.append({
                    'peak_minute': minute,
                    'peak_height': height,
                    'arrival': arrival,
                    'release': release,
                    'period_index': region,
                })
                break
        else:
            raise ValueError('stored peak does not belong to a reserved period')
    return {'reservation': key, 'survey': entry['survey'], 'peaks': physical}
