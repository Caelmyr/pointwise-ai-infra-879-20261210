from reachlag.dispatch.service import printer_rows
from reachlag.ledger.contracts import Collision
from reachlag.workspace import Workbench
from case import RiverCase


class TestDispatch(RiverCase):
    def prepare(self):
        self.fitted()
        self.reserve()
        return self.work.execute('assign', {'assignment': 'morning', 'reservation': 'first-warning', 'gate': 'lower'})

    def packet(self, issued, **overrides):
        return {'assignment': 'morning', 'operator': 'miao', 'digest': issued['digest'], 'observed_minute': 11, **overrides}

    def test_handover_reports_exact_retain_and_release(self):
        issued = self.prepare()
        self.assertEqual(issued['instructions'], [{'minute': 12, 'action': 'retain'}, {'minute': 14, 'action': 'release'}])
        self.assertIsNone(self.handover()['accepted'])
        observed = self.work.execute('accept', self.packet(issued))
        self.assertTrue(observed['first_acceptance'])
        self.assertEqual(self.handover()['accepted']['observed_minute'], 11)

    def test_fractional_and_late_gate_receipt_rejected(self):
        issued = self.prepare()
        for minute, message in ((12.0, 'integer'), (13, 'missed gate entry minute 12')):
            with self.subTest(minute=minute), self.assertRaisesRegex(ValueError, message):
                self.work.execute('accept', self.packet(issued, observed_minute=minute))
        self.assertIsNone(self.handover()['accepted'])
        exact = self.work.execute('accept', self.packet(issued, observed_minute=12))
        self.assertEqual(exact['accepted']['observed_minute'], 12)

    def test_wrong_digest_never_changes_pending_status(self):
        issued = self.prepare()
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.work.execute('accept', self.packet(issued, digest='a' * 64))
        waiting = self.work.execute('check-receipts', {'gate': 'lower', 'at': 15})
        self.assertEqual(waiting['open'], [{'assignment': 'morning', 'due': 12, 'late': True, 'minutes_remaining': 0}])
        self.assertEqual(self.work.execute('gate-plan', {'gate': 'lower'})['assignments'][0]['accepted'], False)

    def test_existing_assignment_cannot_move_gates(self):
        issued = self.prepare()
        with self.assertRaisesRegex(Collision, 'different evidence'):
            self.work.execute('assign', {'assignment': 'morning', 'reservation': 'first-warning', 'gate': 'upper'})
        self.assertEqual(self.handover()['plan']['digest'], issued['digest'])
        self.assertEqual(self.work.execute('gate-plan', {'gate': 'upper'})['assignments'], [])

    def test_receipt_retry_survives_new_workbench(self):
        issued = self.prepare()
        receipt = self.work.execute('accept', self.packet(issued))
        self.work = Workbench(self.location)
        retry = self.work.execute('accept', self.packet(issued))
        self.assertFalse(retry['first_acceptance'])
        self.assertEqual(retry['accepted'], receipt['accepted'])
        with self.assertRaisesRegex(ValueError, 'different acknowledgment'):
            self.work.execute('accept', self.packet(issued, operator='li'))
        self.assertEqual(receipt['accepted']['operator'], self.handover()['accepted']['operator'])

    def test_printer_and_shift_slice_share_the_actual_plan(self):
        issued = self.prepare()
        with self.assertRaisesRegex(ValueError, 'operator-accepted'):
            printer_rows(self.work.store.snapshot(), {'assignment': 'morning'})
        self.work.execute('accept', self.packet(issued))
        printed = printer_rows(self.work.store.snapshot(), {'assignment': 'morning'})
        self.assertEqual(printed[1], ['lower', 14, 'release', 'morning', 'miao', issued['digest']])
        selected = self.work.execute('shift-slice', {'gate': 'lower', 'first': 13, 'last': 16})
        self.assertEqual(selected['actions'], [{'minute':14,'action':'release','assignment':'morning','operator':'miao'}])
