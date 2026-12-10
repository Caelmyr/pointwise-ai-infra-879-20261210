"""Prepare, save and replay physical-lag evidence."""
from hashlib import sha256
import json

from ..gauges.contracts import identifier, number, shape
from ._errors import audit_pairs, compare


def candidates(raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 20:
        raise ValueError('lags must contain 1 through 20 alternatives')
    clean = [number(lag, 'lag', 1, 120) for lag in raw]
    if len(set(clean)) != len(clean):
        raise ValueError('lags must be distinct')
    return tuple(sorted(clean))


def evidence_key(evidence):
    data = json.dumps(evidence, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return sha256(data).hexdigest()


def rate(store, payload):
    shape(payload, ('survey', 'lags'), ('run',))
    source = store.get_sheet(identifier(payload['survey'], 'survey'))
    ranked = compare(source, candidates(payload['lags']))
    evidence = ranked.evidence()
    body = {**evidence, 'fingerprint': evidence_key(evidence)}
    if 'run' in payload:
        key = identifier(payload['run'], 'run')
        store.save_fit(key, body)
        body['run'] = key
    return body


def explain(store, payload):
    shape(payload, ('run', 'lag'))
    key = identifier(payload['run'], 'run')
    model = store.get_fit(key)
    lag = number(payload['lag'], 'lag', 1, 120)
    for score in model['scores']:
        if score['lag'] == lag:
            sheet = store.get_sheet(model['survey'])
            return {
                'run': key,
                'score': score,
                'rows': audit_pairs(sheet, lag, score['minutes']),
                'omitted': model['omitted_minutes'],
            }
    raise ValueError('lag is outside the recorded comparison')


def compare_runs(store, payload):
    """Explain which coordinates changed the physical evidence between two comparisons."""
    shape(payload, ('base', 'other'))
    base, other = [store.get_fit(identifier(payload[key], 'run')) for key in ('base', 'other')]
    if base['survey'] != other['survey']:
        raise ValueError('cannot compare runs from different reaches')
    left, right = [{row['lag']: row for row in item['scores']} for item in (base, other)]
    shared = sorted(left.keys() & right.keys())
    overlap = []
    for lag in shared:
        a, b = left[lag], right[lag]
        old_minutes, new_minutes = set(a['minutes']), set(b['minutes'])
        overlap.append({
            'lag': lag,
            'removed_minutes': sorted(old_minutes - new_minutes),
            'added_minutes': sorted(new_minutes - old_minutes),
            'squared_error_delta': b['squared_error'] - a['squared_error'],
        })
    return {
        'survey': base['survey'],
        'same_winners': base['winners'] == other['winners'],
        'shared_lags': overlap,
        'removed_lags': sorted(left.keys() - right.keys()),
        'added_lags': sorted(right.keys() - left.keys()),
    }
