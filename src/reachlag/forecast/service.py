"""Prepare a shift reservation from the supported travel-time candidates."""
from ..gauges.contracts import identifier, number, shape
from ..gauges.service import MAX_MINUTE
from ._windows import above_threshold, diff, join_periods, minutes, overlap_minutes, project
from .contracts import (
    COVER,
    COMMITTED,
    CONDITIONAL,
    PENDING,
    UNIQUE,
    CandidateWindow,
    Reservation,
)


def candidate_windows(peaks, lags, hold):
    windows = []
    for lag in lags:
        periods = project(peaks, lag, hold)
        arrivals = tuple(sorted(peak_minute + lag for peak_minute, _ in peaks))
        windows.append(CandidateWindow(lag, periods, arrivals))
    return tuple(windows)


def choose_window(registry, payload):
    shape(payload, ('reservation', 'run', 'threshold', 'hold_minutes', 'readings'), ('policy',))
    run = identifier(payload['run'], 'run')
    reservation = identifier(payload['reservation'], 'reservation')
    policy = payload.get('policy', UNIQUE)
    if policy not in (UNIQUE, COVER, CONDITIONAL):
        raise ValueError('policy must be unique, cover or conditional')
    fit = registry.get_fit(run)
    threshold = number(payload['threshold'], 'threshold', 1, 500_000)
    hold = number(payload['hold_minutes'], 'hold length', 1, 60)
    peaks = above_threshold(payload['readings'], threshold)
    if any(minute <= fit['compare'][1] for minute, _ in peaks):
        raise ValueError('forecast peak overlaps the training interval')
    winners = fit['winners']
    if len(winners) == 1:
        lag = winners[0]
        return Reservation(reservation, run, fit['fingerprint'], fit['survey'], lag, threshold, hold,
                           peaks, project(peaks, lag, hold))
    if policy == UNIQUE:
        raise ValueError('reservation requires a unique supported travel time')
    windows = candidate_windows(peaks, winners, hold)
    if policy == COVER:
        cover = join_periods(tuple(period for window in windows for period in window.periods))
        return Reservation(reservation, run, fit['fingerprint'], fit['survey'], None, threshold, hold,
                           peaks, cover, COVER, COMMITTED, windows)
    return Reservation(reservation, run, fit['fingerprint'], fit['survey'], None, threshold, hold,
                       peaks, (), CONDITIONAL, PENDING, windows)


def reserve(registry, payload):
    decision = choose_window(registry, payload)
    return {**decision.document(), 'created': registry.save_reservation(decision)}


def simulate(registry, payload):
    outcome = choose_window(registry, payload).document()
    occupied = minutes(outcome['periods'])
    candidate_minutes = None
    if outcome['status'] == PENDING:
        per_candidate = [minutes(window['periods']) for window in outcome['candidate_windows']]
        candidate_minutes = per_candidate
        occupied = per_candidate[0] if per_candidate else 0
    result = {**outcome, 'occupied_minutes': occupied}
    if candidate_minutes is not None:
        result['candidate_occupied_minutes'] = candidate_minutes
    return result


def confirm_reservation(registry, payload):
    shape(payload, ('reservation', 'observed_arrival'))
    key = identifier(payload['reservation'], 'reservation')
    entry = registry.get_reservation(key)
    if entry['status'] != PENDING:
        raise ValueError('only a conditional reservation can be confirmed by wave-front evidence')
    observed = number(payload['observed_arrival'], 'observed arrival', 0, MAX_MINUTE)
    matches = [window for window in entry['candidate_windows'] if observed in window['arrivals']]
    if not matches:
        raise ValueError('observed minute matches no candidate wave-front arrival')
    if len(matches) > 1:
        raise ValueError('ambiguous wave front: multiple candidate lags still fit')
    chosen, = matches
    updated = {
        **entry,
        'status': COMMITTED,
        'lag': chosen['lag'],
        'periods': [list(period) for period in chosen['periods']],
        'resolution': {
            'observed_arrival': observed,
            'lag': chosen['lag'],
            'run': entry['run'],
            'basis': entry['basis'],
        },
    }
    registry.update_reservation(key, updated)
    return updated


def committed_instructions(entry):
    if entry['status'] != COMMITTED:
        return []
    actions = []
    for start, stop in entry['periods']:
        actions.append({'minute': start, 'action': 'retain'})
        actions.append({'minute': stop, 'action': 'release'})
    return actions


def reserve_audit(registry, payload):
    shape(payload, ('reservation',))
    key = identifier(payload['reservation'], 'reservation')
    entry = registry.get_reservation(key)
    waiting = sorted({arrival for window in entry['candidate_windows'] for arrival in window['arrivals']})
    return {
        **entry,
        'actuatable': entry['status'] == COMMITTED and bool(entry['periods']),
        'committed_instructions': committed_instructions(entry),
        'waiting_arrivals': waiting if entry['status'] == PENDING else [],
    }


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
    if entry['status'] == PENDING:
        raise ValueError('reservation is waiting for wave-front evidence; no peak can be audited yet')
    physical = []
    if not entry['candidate_windows']:
        targets = ({'lag': entry['lag'], 'periods': entry['periods'], 'arrivals': []},)
    else:
        targets = entry['candidate_windows']
    multi_lag = len(targets) > 1
    for window in targets:
        for minute, height in entry['peaks']:
            arrival = minute + window['lag']
            release = arrival + entry['hold_minutes']
            for region, (first, end) in enumerate(window['periods']):
                if first <= arrival and release <= end:
                    record = {
                        'peak_minute': minute,
                        'peak_height': height,
                        'arrival': arrival,
                        'release': release,
                        'period_index': region,
                    }
                    if multi_lag:
                        record['lag'] = window['lag']
                    physical.append(record)
                    break
            else:
                raise ValueError('stored peak does not belong to a reserved period')
    return {'reservation': key, 'survey': entry['survey'], 'peaks': physical}
