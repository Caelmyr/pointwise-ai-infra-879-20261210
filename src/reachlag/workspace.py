"""One worksheet to actual shift handover, used by CLI and HTTP."""
from .dispatch import service as dispatch
from .forecast import service as forecast
from .gates import EXAMPLE, PEAK
from .gateway.contracts import Endpoint
from .gauges import service as gauges
from .gauges.contracts import identifier, shape
from .intake import service as intake
from .lagfit import service as lagfit
from .ledger.service import Notebook


PORT = 18571


def inventory(registry, payload):
    shape(payload, ())
    return registry.overview()


def inspect_chain(registry, payload):
    shape(payload, ('assignment',))
    return registry.trace(identifier(payload['assignment'], 'assignment'))


COMMANDS = (
    (Endpoint('station-audit', 'GET'), gauges.station_audit),
    (Endpoint('compare-runs', 'GET'), lagfit.compare_runs),
    (Endpoint('planned-range', 'GET', integers=('start', 'end')), forecast.planned_range),
    (Endpoint('peak-audit', 'GET'), forecast.peak_audit),
    (Endpoint('reserve-audit', 'GET'), forecast.reserve_audit),
    (Endpoint('shift-slice', 'GET', integers=('first', 'last')), dispatch.shift_slice),
    (Endpoint('check-receipts', 'GET', integers=('at',)), dispatch.resolve_open_receipts),
    (Endpoint('trace', 'GET'), inspect_chain),
    (Endpoint('load', 'POST', True), gauges.record_sheet),
    (Endpoint('ingest', 'POST', True), intake.intake_fragment),
    (Endpoint('assemble', 'POST', True), intake.assemble),
    (Endpoint('intake-status', 'GET'), intake.intake_status),
    (Endpoint('worksheet', 'GET', integers=('first', 'last')), gauges.retrieve),
    (Endpoint('fit', 'POST', True), lagfit.rate),
    (Endpoint('evidence', 'GET', integers=('lag',)), lagfit.explain),
    (Endpoint('simulate', 'POST'), forecast.simulate),
    (Endpoint('reserve', 'POST', True), forecast.reserve),
    (Endpoint('confirm-reserve', 'POST', True), forecast.confirm_reservation),
    (Endpoint('capacity-diff', 'GET'), forecast.compare_reservations),
    (Endpoint('assign', 'POST', True), dispatch.issue),
    (Endpoint('accept', 'POST', True), dispatch.receive),
    (Endpoint('handover', 'GET'), dispatch.handover),
    (Endpoint('gate-plan', 'GET'), dispatch.gate_plan),
    (Endpoint('inventory', 'GET'), inventory),
)


class Workbench:
    endpoints = tuple(rule for rule, _ in COMMANDS)
    operations = {rule.name: (rule, operation) for rule, operation in COMMANDS}

    def __init__(self, state):
        self.store = Notebook(state)

    def execute(self, action, payload):
        if action not in self.operations:
            raise ValueError('unknown gate command')
        rule, callback = self.operations[action]
        if rule.writable:
            with self.store.update() as editable:
                return callback(editable, payload)
        return callback(self.store.snapshot(), payload)


def demonstration(store):
    worksheet = store.execute('load', EXAMPLE)
    fit = store.execute('fit', {'survey': 'creek', 'lags': [3, 1, 2], 'run': 'spring'})
    reservation = store.execute('reserve', {**PEAK, 'reservation': 'first-warning', 'run': 'spring'})
    assignment = store.execute('assign', {'assignment': 'morning', 'gate': 'lower', 'reservation': 'first-warning'})
    accepted = store.execute('accept', {
        'assignment': 'morning', 'operator': 'miao', 'observed_minute': 11, 'digest': assignment['digest'],
    })
    return {'worksheet': worksheet, 'fit': fit, 'reservation': reservation, 'assignment': assignment, 'receipt': accepted}
