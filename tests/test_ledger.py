from copy import deepcopy
import json
from threading import Barrier, Thread

from reachlag.gates import EXAMPLE, FLAT
from reachlag.gauges.service import decode_sheet
from reachlag.ledger.contracts import Collision, Missing, NotebookFormat
from reachlag.workspace import Workbench
from case import RiverCase


class TestLedger(RiverCase):
    def test_successful_write_persists_and_read_snapshot_cannot_write(self):
        self.install()
        before = self.location.read_bytes()
        reopened = Workbench(self.location)
        self.assertEqual(reopened.execute('worksheet', {'survey': 'creek'}), EXAMPLE)
        with self.assertRaisesRegex(RuntimeError, 'read snapshot'):
            reopened.store.snapshot().store_sheet(decode_sheet(FLAT))
        self.assertEqual(self.location.read_bytes(), before)

    def test_failed_transaction_never_publishes_staged_sheet(self):
        self.install()
        before = self.location.read_bytes()
        with self.assertRaisesRegex(Collision, 'different evidence'):
            with self.work.store.update() as edit:
                edit.store_sheet(decode_sheet(FLAT))
                conflicting = deepcopy(EXAMPLE)
                conflicting['upstream'][0][1] = 10
                edit.store_sheet(decode_sheet(conflicting))
        self.assertEqual(self.location.read_bytes(), before)
        self.assertFalse(list(self.location.parent.glob('lag-*')))
        with self.assertRaises(Missing):
            self.work.store.snapshot().get_sheet('flatbank')

    def test_independent_writers_do_not_drop_gauge_sheets(self):
        gate = Barrier(2, timeout=2)
        results = []
        def store_sheet(sheet):
            scope = Workbench(self.location)
            gate.wait()
            results.append(scope.execute('load', sheet)['created'])
        writers = [Thread(target=store_sheet, args=(sheet,)) for sheet in (EXAMPLE, FLAT)]
        for worker in writers:
            worker.start()
        for worker in writers:
            worker.join(2)
            self.assertFalse(worker.is_alive())
        self.assertEqual(results, [True, True])
        self.assertEqual(self.work.execute('inventory', {})['worksheets'], ['creek', 'flatbank'])

    def test_noop_updates_do_not_publish_a_replacement_file(self):
        self.install()
        inode = self.location.stat().st_ino
        self.assertFalse(self.install()['created'])
        self.assertEqual(self.location.stat().st_ino, inode)

    def test_bad_schema_bytes_and_nested_type_report_true_failure(self):
        fixtures = ('{', '{"format":"bad"}', json.dumps({
            'format':'reachlag-notebook-1','worksheets':[],'comparisons':{},'reservations':{},'handover':{},'received':{},
        }))
        for document in fixtures:
            self.location.write_text(document, encoding='utf-8')
            with self.subTest(document=document), self.assertRaises(NotebookFormat):
                self.install()
            self.assertEqual(self.location.read_text(encoding='utf-8'), document)

    def test_trace_pins_comparison_and_checks_integrity(self):
        initial = self.start()
        trace = self.work.execute('trace', {'assignment': 'morning'})
        self.assertEqual(trace['clock_range'], [1, 4])
        self.assertEqual(trace['comparison']['fingerprint'], initial['fit']['fingerprint'])
        self.assertEqual(trace['receipt']['operator'], 'miao')
        notebook = json.loads(self.location.read_text())
        notebook['reservations']['first-warning']['basis'] = 'stale'
        self.location.write_text(json.dumps(notebook))
        with self.assertRaisesRegex(ValueError, 'does not match its comparison'):
            self.work.execute('trace', {'assignment': 'morning'})
