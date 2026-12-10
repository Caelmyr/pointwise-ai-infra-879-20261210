from copy import deepcopy

from reachlag.gauges.service import decode_sheet
from reachlag.gates import EXAMPLE
from reachlag.ledger.contracts import Collision
from case import RiverCase


class TestGauges(RiverCase):
    def test_unordered_rows_sorted_by_absolute_minute(self):
        shuffled = deepcopy(EXAMPLE)
        shuffled['upstream'].reverse()
        shuffled['downstream'] = shuffled['downstream'][2:] + shuffled['downstream'][:2]
        self.assertEqual(decode_sheet(shuffled), decode_sheet(EXAMPLE))
        observed = self.install(shuffled)
        self.assertEqual(observed['coverage']['upstream']['compare_spans'], [[1, 5]])
        self.assertFalse(self.install()['created'])

    def test_gapped_coverage_does_not_rebase_absolute_minutes(self):
        row = deepcopy(EXAMPLE)
        del row['upstream'][1]
        spans = self.install(row)['coverage']['upstream']
        self.assertEqual(spans, {'first': 1, 'last': 4, 'recorded': 3, 'compare_spans': [[1, 2], [3, 5]]})
        filtered = self.work.execute('worksheet', {'survey': 'creek', 'station': 'upstream', 'first': 2, 'last': 3})
        self.assertEqual(filtered['readings'], [[3, 5]])
        self.assertEqual(filtered['compare'], [1, 4])

    def test_duplicate_absolute_minute_is_rejected_before_write(self):
        for height in (7, 8):
            sample = deepcopy(EXAMPLE)
            sample['upstream'].append([1, height])
            with self.subTest(height=height), self.assertRaisesRegex(ValueError, 'repeats absolute minute 1'):
                self.install(sample)
        self.assertEqual(self.work.execute('inventory', {})['worksheets'], [])

    def test_bounded_counts_reject_booleans_and_float_aliases(self):
        for reading in ([True, 1], [3.0, 4], [5, float('inf')], [-1, 1], [1, -500_001]):
            sample = deepcopy(EXAMPLE)
            sample['upstream'] = [reading]
            with self.subTest(reading=reading), self.assertRaisesRegex(ValueError, 'integer'):
                decode_sheet(sample)

    def test_canonical_sheet_preserves_original_evidence_on_rewrite_attempt(self):
        self.install()
        conflicting = deepcopy(EXAMPLE)
        conflicting['downstream'][2][1] = 10
        with self.assertRaisesRegex(Collision, 'different evidence'):
            self.install(conflicting)
        self.assertEqual(self.work.execute('worksheet', {'survey':'creek'}), EXAMPLE)

    def test_range_validation_uses_named_station(self):
        self.install()
        for query, message in (({'first': 3}, 'select upstream'),
                               ({'station': 'south'}, 'select upstream'),
                               ({'station': 'upstream', 'first': 3, 'last': 2}, 'last must be')):
            with self.subTest(query=query), self.assertRaisesRegex(ValueError, message):
                self.work.execute('worksheet', {'survey': 'creek', **query})

    def test_empty_station_cannot_masquerade_as_zero_height(self):
        sample = deepcopy(EXAMPLE)
        sample['downstream'] = []
        with self.assertRaisesRegex(ValueError, 'both stations'):
            decode_sheet(sample)
