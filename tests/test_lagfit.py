from copy import deepcopy
from fractions import Fraction

from reachlag.gates import EXAMPLE, FLAT
from reachlag.gauges.service import decode_sheet
from reachlag.lagfit._errors import compare
from case import RiverCase


class TestLagFit(RiverCase):
    def test_exact_lag_errors_are_squared_after_pairing(self):
        expected = {1: 191, 2: 0, 3: 159}
        fitted = self.fitted()
        self.assertEqual(fitted['winners'], [2])
        for score in fitted['scores']:
            lag = score['lag']
            self.assertEqual(score['squared_error'], expected[lag])
            self.assertEqual(Fraction(score['mean_squared_error']), Fraction(expected[lag], 4))
            probe = self.work.execute('evidence', {'run': 'spring', 'lag': lag})
            self.assertEqual([row['down_minute'] - row['up_minute'] for row in probe['rows']], [lag] * 4)
            self.assertEqual(sum(row['residual']**2 for row in probe['rows']), expected[lag])

    def test_missing_minute_removed_from_every_lag_on_shared_support(self):
        partial = deepcopy(EXAMPLE)
        partial['downstream'] = [item for item in partial['downstream'] if item[0] != 3]
        sheet = decode_sheet(partial)
        replay = compare(sheet, (1, 2, 3)).evidence()
        self.assertEqual(replay['omitted_minutes'], [1, 2])
        self.assertEqual([score['minutes'] for score in replay['scores']], [[3, 4]] * 3)
        self.assertEqual([score['pairs'] for score in replay['scores']], [2, 2, 2])
        self.assertEqual(replay['winners'], [2])

    def test_no_shared_coverage_cannot_win_with_zero_loss(self):
        sample = deepcopy(EXAMPLE)
        sample['downstream'] = [[9, 1]]
        self.install(sample)
        fitted = self.fit()
        self.assertEqual(fitted['winners'], [])
        self.assertEqual(fitted['omitted_minutes'], [1, 2, 3, 4])
        for score in fitted['scores']:
            self.assertEqual(score['squared_error'], 0)
            self.assertIsNone(score['mean_squared_error'])

    def test_tied_physical_lags_all_reported_in_canonical_order(self):
        self.install(FLAT)
        first = self.fit('flatbank', [3, 1])
        second = self.fit('flatbank', [1, 3], name='alternate')
        self.assertEqual(first['winners'], [1, 3])
        self.assertEqual([row['squared_error'] for row in first['scores']], [16, 16])
        self.assertEqual(first['fingerprint'], second['fingerprint'])

    def test_accumulator_keeps_integer_precision_for_large_errors(self):
        count = 20_001
        records = {'survey': 'test', 'compare': [0, count - 1],
                   'upstream': [[i, -499_999] for i in range(count)],
                   'downstream': [[i + 1, 499_998] for i in range(count)]}
        evidence = compare(decode_sheet(records), (1,)).evidence()['scores'][0]
        self.assertEqual(evidence['squared_error'], count * 999_997**2)
        self.assertGreater(evidence['squared_error'], 2**53)
        self.assertEqual(evidence['mean_squared_error'], str(999_997**2))

    def test_duplicate_candidate_never_skews_evidence_or_writes_run(self):
        self.install()
        for lags in ([2, 2], [0], [True], [], [121]):
            with self.subTest(lags=lags), self.assertRaisesRegex(ValueError, 'lag'):
                self.fit(lags=lags)
        self.assertEqual(self.work.execute('inventory', {})['comparisons'], [])

    def test_unrecorded_lag_is_not_silently_recalculated(self):
        self.install()
        self.fit(lags=[2])
        with self.assertRaisesRegex(ValueError, 'outside the recorded'):
            self.work.execute('evidence', {'run': 'spring', 'lag': 1})

    def test_independent_cartesian_reference_on_irregular_station_minutes(self):
        from random import Random

        generator = Random(1701)
        for trial in range(35):
            upper = [[minute, generator.randint(-5, 12)] for minute in range(2, 15) if generator.random() > 0.2]
            lower = [[minute, generator.randint(-5, 12)] for minute in range(2, 22) if generator.random() > 0.2]
            options = sorted(generator.sample(range(1, 6), 3))
            source = {'survey':'check','compare':[3,12],'upstream':upper,'downstream':lower}
            start, end = source['compare']
            expected = {}
            for lag in options:
                pairs = [(minute, low - high) for minute, high in upper for offset, low in lower
                         if start <= minute <= end and offset == minute + lag]
                expected[lag] = dict(pairs)
            intersection = set.intersection(*(set(m) for m in expected.values()))
            ranked = compare(decode_sheet(source), options).evidence()
            with self.subTest(trial=trial):
                self.assertEqual(ranked['omitted_minutes'], sorted(set(range(start, end + 1)) - intersection))
                for row in ranked['scores']:
                    expected_values = [expected[row['lag']][minute] for minute in sorted(intersection)]
                    self.assertEqual(row['signed_error'], sum(expected_values))
                    self.assertEqual(row['squared_error'], sum(value * value for value in expected_values))
                    self.assertEqual(row['minutes'], sorted(intersection))

    def test_closest_supported_lag_does_not_relabel_identical_adjacent_waves(self):
        sheet = decode_sheet({
            'survey':'two-peaks','compare':[10,14],
            'upstream':[[10,7],[11,-4],[12,7],[13,-4],[14,7]],
            'downstream':[[11,0],[12,7],[13,-4],[14,7],[15,-4],[16,7],[17,-4],[18,7]],
        })
        comparison = compare(sheet, (1,2,4))
        self.assertEqual(comparison.winners, (2,4))
        self.assertEqual(comparison.series[1].observed, (10,11,12,13,14))
        self.assertEqual(comparison.series[2].squared, 0)

    def test_large_worksheet_energy_round_trips_through_saved_comparison(self):
        total = 10_001
        self.install({'survey':'large','compare':[0,total-1], 'upstream':[[i,-500_000] for i in range(total)],
                      'downstream':[[i+1,500_000] for i in range(total)]})
        self.fit('large', [1], 'high-energy')
        from reachlag.workspace import Workbench
        stored = Workbench(self.location).store.snapshot().get_fit('high-energy')
        self.assertEqual(stored['scores'][0]['squared_error'], total * 10**12)
        self.assertEqual(stored['scores'][0]['pairs'], total)
