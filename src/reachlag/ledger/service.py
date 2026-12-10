"""Access one immutable, inspectable generation of the gate notebook."""
from contextlib import contextmanager
from pathlib import Path

from ..gauges.service import decode_sheet
from ._notebook import publish, read_notebook, write_lock
from .contracts import Collision, Missing


class Notebook:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def update(self):
        with write_lock(self.path):
            data = read_notebook(self.path)
            scope = Records(data, editing=True)
            yield scope
            if scope.changed:
                publish(self.path, data)

    def snapshot(self):
        return Records(read_notebook(self.path), editing=False)


class Records:
    def __init__(self, data, editing):
        self.data = data
        self.editing = editing
        self.changed = False

    def _store(self, section, key, value):
        if not self.editing:
            raise RuntimeError('read snapshot cannot write')
        old = self.data[section].get(key)
        if old is not None and old != value:
            raise Collision(f'{section} key {key} already records different evidence')
        if old is not None:
            return False
        self.data[section][key] = value
        self.changed = True
        return True

    def _lookup(self, section, key):
        try:
            return self.data[section][key]
        except KeyError as error:
            raise Missing(f'unknown {section} key {key}') from error

    def store_sheet(self, sheet):
        return self._store('worksheets', sheet.key, sheet.as_dict())

    def get_intake(self, key):
        return self._lookup('intake', key)

    def has_intake(self, key):
        return key in self.data['intake']

    def save_intake(self, key, document):
        return self._store('intake', key, document)

    def append_intake(self, key, document):
        self._lookup('intake', key)
        self.data['intake'][key] = document
        self.changed = True
        return True

    def update_reservation(self, key, document):
        self._lookup('reservations', key)
        self.data['reservations'][key] = document
        self.changed = True
        return True

    def get_sheet(self, key):
        return decode_sheet(self._lookup('worksheets', key))

    def save_fit(self, key, snapshot):
        return self._store('comparisons', key, dict(snapshot))

    def get_fit(self, key):
        return self._lookup('comparisons', key)

    def save_reservation(self, reservation):
        return self._store('reservations', reservation.key, reservation.document())

    def get_reservation(self, key):
        return self._lookup('reservations', key)

    def save_dispatch(self, dispatch):
        return self._store('handover', dispatch['assignment'], dispatch)

    def save_receipt(self, key, record):
        self._lookup('handover', key)
        return self._store('received', key, record)

    def get_dispatch(self, key):
        return self._lookup('handover', key), self.data['received'].get(key)

    def for_gate(self, gate):
        plans = sorted(self.data['handover'].values(), key=lambda item: (item['instructions'][0]['minute'], item['assignment']))
        return [self.get_dispatch(plan['assignment']) for plan in plans if plan['gate'] == gate]

    def overview(self):
        return {
            'worksheets': sorted(self.data['worksheets']),
            'intake': sorted(self.data['intake']),
            'comparisons': sorted(self.data['comparisons']),
            'reservations': sorted(self.data['reservations']),
            'open_assignments': sorted(self.data['handover'].keys() - self.data['received'].keys()),
            'accepted_assignments': sorted(self.data['received']),
        }

    def trace(self, key):
        plan, reply = self.get_dispatch(key)
        reservation = self.get_reservation(plan['reservation'])
        compared = self.get_fit(reservation['run'])
        if compared['fingerprint'] != reservation['basis']:
            raise ValueError('stored reservation does not match its comparison')
        if reservation['basis'] != plan['basis']:
            raise ValueError('stored handover does not match its reservation')
        sheet = self.get_sheet(reservation['survey'])
        return {
            'plan': plan,
            'reservation': reservation,
            'comparison': compared,
            'clock_range': [sheet.first, sheet.last],
            'receipt': reply,
        }
