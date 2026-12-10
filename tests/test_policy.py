import json
from pathlib import Path

from reachlag.gates import EXAMPLE
from reachlag.ledger.contracts import Collision
from reachlag.workspace import Workbench
from case import RiverCase


EXAMPLES = Path(__file__).resolve().parent.parent / 'examples'
FIT_FLAT = json.loads((EXAMPLES / 'fit-flatbank.json').read_text(encoding='utf-8'))
RESERVE_FLAT = json.loads((EXAMPLES / 'reserve-flatbank.json').read_text(encoding='utf-8'))


class TestAmbiguousLagPolicy(RiverCase):
    def install_flatbank(self):
        fragments = json.loads((EXAMPLES / 'flatbank-fragments.json').read_text(encoding='utf-8'))
        for piece in fragments['fragments']:
            self.work.execute('ingest', {
                'survey': 'flatbank', 'compare': fragments['compare'],
                'station': piece['station'], 'fragment': piece['fragment'], 'readings': piece['readings'],
            })
        self.work.execute('assemble', {'survey': 'flatbank'})
        return self.work.execute('fit', FIT_FLAT)

    def reserve(self, name, policy):
        return self.work.execute('reserve', {**RESERVE_FLAT, 'reservation': name, 'policy': policy})

    def test_two_candidates_share_error_and_common_minutes(self):
        fit = self.install_flatbank()
        self.assertEqual(fit['winners'], [1, 3])
        self.assertEqual({score['lag']: score['squared_error'] for score in fit['scores']}, {1: 16, 3: 16})
        self.assertTrue(all(score['minutes'] == [1, 2, 3, 4] for score in fit['scores']))

    def test_unique_policy_still_refuses_an_ambiguous_tie(self):
        self.install_flatbank()
        with self.assertRaisesRegex(ValueError, 'unique supported travel time'):
            self.work.execute('reserve', RESERVE_FLAT)
        self.assertEqual(self.work.execute('inventory', {})['reservations'], [])

    def test_conditional_reservation_waits_and_cannot_actuate_the_gate(self):
        self.install_flatbank()
        pending = self.reserve('flat-pending', 'conditional')
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual(pending['periods'], [])
        self.assertEqual(pending['lag'], None)
        windows = {window['lag']: window['periods'] for window in pending['candidate_windows']}
        self.assertEqual(windows, {1: [[11, 13]], 3: [[13, 15]]})
        audit = self.work.execute('reserve-audit', {'reservation': 'flat-pending'})
        self.assertFalse(audit['actuatable'])
        self.assertEqual(audit['waiting_arrivals'], [11, 13])
        self.assertEqual(audit['committed_instructions'], [])
        with self.assertRaisesRegex(ValueError, 'waiting for wave-front evidence'):
            self.work.execute('assign', {'assignment': 'x', 'reservation': 'flat-pending', 'gate': 'lower'})
        with self.assertRaisesRegex(ValueError, 'waiting for wave-front evidence'):
            self.work.execute('peak-audit', {'reservation': 'flat-pending'})

    def test_wave_front_evidence_confirms_exactly_one_candidate(self):
        self.install_flatbank()
        self.reserve('flat-pending', 'conditional')
        confirmed = self.work.execute('confirm-reserve',
                                      {'reservation': 'flat-pending', 'observed_arrival': 13})
        self.assertEqual(confirmed['status'], 'committed')
        self.assertEqual(confirmed['lag'], 3)
        self.assertEqual(confirmed['periods'], [[13, 15]])
        self.assertEqual(confirmed['resolution']['observed_arrival'], 13)
        assignment = self.work.execute('assign',
                                       {'assignment': 'late-wave', 'reservation': 'flat-pending', 'gate': 'lower'})
        self.assertEqual([(item['minute'], item['action']) for item in assignment['instructions']],
                         [(13, 'retain'), (15, 'release')])
        with self.assertRaisesRegex(ValueError, 'only a conditional reservation'):
            self.work.execute('confirm-reserve',
                              {'reservation': 'flat-pending', 'observed_arrival': 13})

    def test_unmatched_arrival_is_rejected_without_changing_the_wait(self):
        self.install_flatbank()
        self.reserve('flat-pending', 'conditional')
        for arrival in (10, 12, 14):
            with self.subTest(arrival=arrival), self.assertRaisesRegex(ValueError, 'no candidate wave-front'):
                self.work.execute('confirm-reserve',
                                  {'reservation': 'flat-pending', 'observed_arrival': arrival})
        audit = self.work.execute('reserve-audit', {'reservation': 'flat-pending'})
        self.assertEqual(audit['waiting_arrivals'], [11, 13])

    def test_cover_policy_commits_a_continuous_four_minute_window(self):
        self.install_flatbank()
        cover = self.reserve('flat-cover', 'cover')
        self.assertEqual(cover['status'], 'committed')
        self.assertEqual(cover['periods'], [[11, 15]])
        self.assertEqual(cover['lag'], None)
        audit = self.work.execute('reserve-audit', {'reservation': 'flat-cover'})
        self.assertTrue(audit['actuatable'])
        self.assertEqual([(item['minute'], item['action']) for item in audit['committed_instructions']],
                         [(11, 'retain'), (15, 'release')])
        assignment = self.work.execute('assign',
                                       {'assignment': 'cover-shift', 'reservation': 'flat-cover', 'gate': 'lower'})
        self.assertEqual([(item['minute'], item['action']) for item in assignment['instructions']],
                         [(11, 'retain'), (15, 'release')])
        handover = self.work.execute('handover', {'assignment': 'cover-shift'})
        self.assertEqual(handover['commitment']['status'], 'committed')
        self.assertFalse(handover['commitment']['waiting'])

    def test_cover_and_conditional_each_occupy_two_candidate_minutes_vs_four_merged(self):
        self.install_flatbank()
        cover = self.reserve('flat-cover', 'cover')
        conditional = self.reserve('flat-pending', 'conditional')
        simulated = self.work.execute('simulate', {**RESERVE_FLAT, 'reservation': 'preview', 'policy': 'conditional'})
        self.assertEqual(simulated['candidate_occupied_minutes'], [2, 2])
        self.assertEqual(simulated['occupied_minutes'], 2)
        self.assertEqual(sum(end - start for start, end in cover['periods']), 4)
        self.assertEqual(conditional['periods'], [])
        for window in conditional['candidate_windows']:
            self.assertEqual(sum(end - start for start, end in window['periods']), 2)

    def test_normal_shift_receipt_survives_alongside_the_ambiguous_reservation(self):
        demonstration = self.start()
        self.install_flatbank()
        self.reserve('flat-pending', 'conditional')
        reopened = Workbench(self.location)
        handover = reopened.execute('handover', {'assignment': 'morning'})
        self.assertEqual(handover['accepted'], demonstration['receipt']['accepted'])
        self.assertEqual([(item['minute'], item['action']) for item in handover['plan']['instructions']],
                         [(12, 'retain'), (14, 'release')])
        pending = reopened.execute('reserve-audit', {'reservation': 'flat-pending'})
        self.assertEqual(pending['status'], 'pending')
        self.assertFalse(pending['actuatable'])

    def test_invalid_policy_is_rejected(self):
        self.install_flatbank()
        with self.assertRaisesRegex(ValueError, 'policy must be'):
            self.work.execute('reserve', {**RESERVE_FLAT, 'reservation': 'bad', 'policy': 'guess'})

    def test_second_confirmation_uses_its_own_basis_without_retiming_morning(self):
        self.start()
        self.install_flatbank()
        self.reserve('flat-pending', 'conditional')
        self.work.execute('confirm-reserve', {'reservation': 'flat-pending', 'observed_arrival': 11})
        self.work.execute('assign', {'assignment': 'fast-wave', 'reservation': 'flat-pending', 'gate': 'east'})
        plans = self.work.execute('gate-plan', {'gate': 'east'})['assignments']
        self.assertEqual([(i['minute'], i['action']) for i in plans[0]['actions']],
                         [(11, 'retain'), (13, 'release')])
        morning = self.work.execute('trace', {'assignment': 'morning'})
        self.assertEqual(morning['reservation']['periods'], [[12, 14]])
