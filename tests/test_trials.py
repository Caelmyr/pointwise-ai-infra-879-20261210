import unittest

from reachlag.trials.contracts import Settings
from reachlag.trials.service import bench, clock_check, cut_check, fuzz, omission_check


class TestTrials(unittest.TestCase):
    def test_bench_keeps_nondivisible_tail_for_both_gauges(self):
        compared = bench(Settings(121, 13, 99, 1))
        self.assertEqual(compared['packets'], [10, 10])
        self.assertEqual(compared['tail_lengths'], [4, 6])
        self.assertEqual(compared['result']['winners'], [2])
        self.assertEqual(compared['result']['scores'][1]['pairs'], 121)

    def test_cut_one_and_overlarge_cut_preserve_exact_result(self):
        compared = cut_check(Settings(19, 3, 3, 1), [1, 6, 125])
        self.assertEqual([row['same_evidence'] for row in compared['steps']], [True] * 3)
        self.assertEqual([row['packets'] for row in compared['steps']], [[19, 21], [4, 4], [1, 1]])

    def test_absolute_clock_shift_and_scale_keep_rank_and_exact_energy(self):
        adjusted = clock_check(Settings(35, 11, 51, 1), offset=76, factor=3)
        self.assertTrue(adjusted['same_winners'])
        for row in adjusted['pairs']:
            self.assertTrue(row['same_pairs'])
            self.assertEqual(row['before_energy'] * 9, row['after_energy'])
            self.assertEqual(row['expected_energy'], row['after_energy'])

    def test_fuzz_is_reproducible_over_random_orders_and_cut_plans(self):
        options = Settings(127, 17, 78, 10)
        self.assertEqual(fuzz(options), fuzz(options))
        self.assertEqual(fuzz(options), {'ok': True, 'trials': 10, 'seed': 78})

    def test_one_missing_downstream_minute_removes_three_affected_upstream_minutes(self):
        evidence = omission_check(Settings(19, 5, 71, 1), 15)
        self.assertEqual(evidence['omitted_upstream_minutes'], [12, 13, 14])
        self.assertEqual(evidence['remaining_pairs'], [16, 16, 16])
        self.assertEqual(evidence['baseline_pairs'], 19)

    def test_rejects_negative_and_zero_runner_shapes(self):
        options = [(0, 1, 1, 1), (1, 0, 1, 1), (1, 1, -1, 1), (1, 1, 1, 0)]
        for shape in options:
            with self.subTest(shape=shape), self.assertRaisesRegex(ValueError, 'integer'):
                fuzz(Settings(*shape))
