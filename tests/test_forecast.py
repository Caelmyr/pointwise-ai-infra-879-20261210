from reachlag.gates import FLAT, PEAK
from case import RiverCase


class TestForecast(RiverCase):
    def setUp(self):
        super().setUp()
        self.fitted()

    def test_full_qualifying_warning_uses_absolute_arrival_and_hold(self):
        reserved = self.reserve()
        self.assertEqual(reserved['periods'], [[12, 14]])
        self.assertEqual(reserved['peaks'], [[10, 14]])
        self.assertEqual(reserved['lag'], 2)
        self.assertFalse(self.reserve()['created'])

    def test_overlapping_and_adjacent_windows_never_double_charge_minutes(self):
        reserved = self.reserve(readings=[[15, 9], [12, 10], [11, 14], [10, 15], [16, 16]])
        self.assertEqual(reserved['peaks'], [[10, 15], [11, 14], [12, 10], [16, 16]])
        self.assertEqual(reserved['periods'], [[12, 16], [18, 20]])
        simulated = self.work.execute('simulate', {
            'reservation': 'other', 'run': 'spring', **PEAK, 'readings': [[10, 10], [12, 10]],
        })
        self.assertEqual(simulated['periods'], [[12, 16]])
        self.assertEqual(simulated['occupied_minutes'], 4)
        self.assertEqual(self.work.execute('inventory', {})['reservations'], ['first-warning'])

    def test_tied_lag_keeps_existing_action_and_creates_no_new_plan(self):
        first = self.reserve()
        self.install(FLAT)
        self.fit('flatbank', [1, 3], name='tie')
        with self.assertRaisesRegex(ValueError, 'unique supported travel time'):
            self.reserve('needs-choice', run='tie')
        saved = self.work.store.snapshot().get_reservation('first-warning')
        self.assertEqual(saved['periods'], first['periods'])
        self.assertEqual(self.work.execute('inventory', {})['reservations'], ['first-warning'])

    def test_new_signal_cannot_overlap_fit_interval(self):
        with self.assertRaisesRegex(ValueError, 'overlaps the training interval'):
            self.reserve(readings=[[4, 14], [10, 14]])
        self.assertEqual(self.work.execute('inventory', {})['reservations'], [])

    def test_below_threshold_readings_do_not_create_false_window(self):
        outcome = self.reserve(readings=[[8, 0], [9, 9], [10, -10]])
        self.assertEqual(outcome['periods'], [])
        self.assertEqual(outcome['peaks'], [])
        with self.assertRaisesRegex(ValueError, 'no retained interval'):
            self.work.execute('assign', {'assignment':'none','gate':'lower','reservation':'first-warning'})

    def test_window_diff_names_both_released_and_new_minutes(self):
        self.reserve('old', readings=[[10, 14], [15, 14]], hold_minutes=4)
        self.reserve('new', readings=[[11, 14], [15, 14], [24, 14]], hold_minutes=3)
        change = self.work.execute('capacity-diff', {'previous': 'old', 'proposed': 'new'})
        self.assertEqual(change['releases'], [[12, 13], [20, 21]])
        self.assertEqual(change['extra_capacity_periods'], [[26, 29]])
        self.assertEqual(change['minutes_delta'], 1)
        self.assertEqual(change['unchanged_minutes'], 6)

    def test_peak_audit_keeps_each_origin_when_hold_windows_coalesce(self):
        self.reserve(readings=[[10, 11], [11, 12], [13, 13]])
        traced = self.work.execute('peak-audit', {'reservation':'first-warning'})
        self.assertEqual([row['peak_minute'] for row in traced['peaks']], [10,11,13])
        self.assertEqual([row['period_index'] for row in traced['peaks']], [0,0,0])
        self.assertEqual([row['arrival'] for row in traced['peaks']], [12,13,15])
        self.assertEqual([row['release'] for row in traced['peaks']], [14,15,17])

    def test_shifted_period_diff_matches_direct_minutes_for_varied_signal_patterns(self):
        from random import Random

        generator = Random(234)
        for trial in range(12):
            days = []
            for site in ('a', 'b'):
                peaks = generator.sample(range(10, 30), 4)
                hold = generator.randrange(1, 6)
                name = f'{site}-{trial}'
                work = self.reserve(name, readings=[[minute,20] for minute in peaks], hold_minutes=hold)
                expected = {time for minute in peaks for time in range(minute + 2, minute + 2 + hold)}
                reported = {time for start,end in work['periods'] for time in range(start,end)}
                self.assertEqual(reported, expected)
                days.append((name, expected))
            changes = self.work.execute('capacity-diff', {'previous':days[0][0],'proposed':days[1][0]})
            a,b = days[0][1],days[1][1]
            removed = {time for start,end in changes['releases'] for time in range(start,end)}
            extra = {time for start,end in changes['extra_capacity_periods'] for time in range(start,end)}
            self.assertEqual(removed, a-b)
            self.assertEqual(extra, b-a)
            self.assertEqual(changes['minutes_delta'], len(b)-len(a))
            self.assertEqual(changes['unchanged_minutes'], len(a & b))
