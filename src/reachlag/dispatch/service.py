"""Issue actual retain/release times and take signed operator receipt."""
from ..gauges.contracts import identifier, shape
from ._handoff import acceptance, confirm, envelope, instructions
from .contracts import Assignment


def issue(registry, payload):
    shape(payload, ('assignment', 'reservation', 'gate'))
    key = identifier(payload['assignment'], 'assignment')
    res_id = identifier(payload['reservation'], 'reservation')
    gate = identifier(payload['gate'], 'gate')
    reservation = registry.get_reservation(res_id)
    if reservation.get('status') == 'pending':
        raise ValueError('conditional reservation is waiting for wave-front evidence and cannot be assigned')
    command = tuple(instructions(reservation['periods']))
    if not command:
        raise ValueError('no retained interval to hand over')
    data = envelope(Assignment(key, res_id, gate, reservation['basis'], command))
    created = registry.save_dispatch(data)
    return {**data, 'created': created}


def receive(registry, payload):
    reply = acceptance(payload)
    key = identifier(payload['assignment'], 'assignment')
    delivery, prior = registry.get_dispatch(key)
    confirm(delivery, reply)
    record = reply.as_dict()
    if prior is not None:
        if prior != record:
            raise ValueError('assignment already has different acknowledgment')
        return {'assignment': key, 'accepted': prior, 'first_acceptance': False}
    registry.save_receipt(key, record)
    return {'assignment': key, 'accepted': record, 'first_acceptance': True}


def handover(registry, payload):
    shape(payload, ('assignment',))
    assignment = identifier(payload['assignment'], 'assignment')
    planned, received = registry.get_dispatch(assignment)
    reservation = registry.get_reservation(planned['reservation'])
    return {
        'plan': planned,
        'accepted': received,
        'commitment': {
            'reservation': planned['reservation'],
            'status': reservation['status'],
            'policy': reservation['policy'],
            'lag': reservation['lag'],
            'periods': reservation['periods'],
            'waiting': reservation['status'] == 'pending',
        },
    }


def gate_plan(registry, payload):
    shape(payload, ('gate',))
    gate = identifier(payload['gate'], 'gate')
    plans = registry.for_gate(gate)
    return {
        'gate': gate,
        'assignments': [
            {'assignment': plan['assignment'], 'actions': plan['instructions'], 'accepted': receipt is not None}
            for plan, receipt in plans
        ],
    }


def shift_slice(registry, payload):
    """Show issued actions and operator readiness within a gate's actual shift."""
    from ..gauges.contracts import number

    shape(payload, ('gate', 'first', 'last'))
    gate = identifier(payload['gate'], 'gate')
    first = number(payload['first'], 'first minute', 0, 10_000_180)
    last = number(payload['last'], 'last minute', first, 10_000_180)
    plans = registry.for_gate(gate)
    actions = []
    for plan, receipt in plans:
        for instruction in plan['instructions']:
            if first <= instruction['minute'] <= last:
                actions.append({
                    **instruction,
                    'assignment': plan['assignment'],
                    'operator': receipt['operator'] if receipt is not None else None,
                })
    actions.sort(key=lambda row: (row['minute'], row['assignment'], row['action']))
    return {'gate': gate, 'range': [first, last], 'actions': actions}


def resolve_open_receipts(registry, payload):
    from ..gauges.contracts import number

    shape(payload, ('gate', 'at'))
    gate = identifier(payload['gate'], 'gate')
    now = number(payload['at'], 'current minute', 0, 10_000_180)
    waiting = []
    for plan, receipt in registry.for_gate(gate):
        if receipt is not None:
            continue
        deadline = plan['instructions'][0]['minute']
        waiting.append({
            'assignment': plan['assignment'],
            'due': deadline,
            'late': now > deadline,
            'minutes_remaining': max(0, deadline - now),
        })
    return {'gate': gate, 'at': now, 'open': waiting}


def printer_rows(registry, payload):
    """Return the actual wire rows the shift printer uses for staffed handovers."""
    ticket = handover(registry, payload)
    if ticket['accepted'] is None:
        raise ValueError('printer requires an operator-accepted handover')
    plan = ticket['plan']
    operator = ticket['accepted']['operator']
    return [
        [plan['gate'], instruction['minute'], instruction['action'], plan['assignment'], operator, plan['digest']]
        for instruction in plan['instructions']
    ]
