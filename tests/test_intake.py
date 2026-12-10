import json
from copy import deepcopy

from reachlag.ledger.contracts import Collision, NotebookFormat, assert_format, empty_document
from reachlag.workspace import Workbench
from case import RiverCase


FRAGMENTS = json.loads((__import__('pathlib').Path(__file__).resolve().parent.parent
                        / 'examples' / 'creek-fragments.json').read_text(encoding='utf-8'))
FULL = json.loads((__import__('pathlib').Path(__file__).resolve().parent.parent
                   / 'examples' / 'creek.json').read_text(encoding='utf-8'))


def packet(piece, survey='creek', compare=None):
    return {
        'survey': survey,
        'compare': compare if compare is not None else [1, 4],
        'station': piece['station'],
        'fragment': piece['fragment'],
        'readings': piece['readings'],
    }


class TestIntake(RiverCase):
    def feed(self, order=None):
        pieces = FRAGMENTS['fragments']
        for piece in (order if order is not None else pieces):
            self.work.execute('ingest', packet(piece))

    def test_fragments_assemble_into_the_identical_full_worksheet(self):
        self.feed(reversed(FRAGMENTS['fragments']))
        result = self.work.execute('assemble', {'survey': 'creek'})
        self.assertTrue(result['created'])
        self.assertEqual(self.work.execute('worksheet', {'survey': 'creek'}), FULL)
        self.assertEqual(result['fragments'],
                         ['downstream-1', 'downstream-2', 'downstream-3', 'upstream-1', 'upstream-2'])
        self.assertFalse(self.work.execute('assemble', {'survey': 'creek'})['created'])

    def test_intake_status_reports_per_station_fragments_and_ranges(self):
        self.feed([FRAGMENTS['fragments'][3], FRAGMENTS['fragments'][4]])
        status = self.work.execute('intake-status', {'survey': 'creek'})
        self.assertFalse(status['assembled'])
        self.assertEqual(status['fragment_count'], 2)
        self.assertEqual(status['stations']['upstream']['fragments'], ['upstream-1', 'upstream-2'])
        self.assertEqual(status['stations']['upstream']['measured_ranges'], [[1, 5]])
        self.assertEqual(status['stations']['downstream']['recorded'], 0)
        with self.assertRaisesRegex(ValueError, 'both stations'):
            self.work.execute('assemble', {'survey': 'creek'})

    def test_gap_is_preserved_never_filled_with_zero(self):
        self.work.execute('ingest', packet({'station': 'upstream', 'fragment': 'a',
                                            'readings': [[1, 7]]}, compare=[1, 4]))
        self.work.execute('ingest', packet({'station': 'upstream', 'fragment': 'b',
                                            'readings': [[3, 5], [4, 0]]}, compare=[1, 4]))
        self.work.execute('ingest', packet({'station': 'downstream', 'fragment': 'd',
                                            'readings': [[3, 7], [4, 14], [5, 5], [6, 0], [7, 2]]},
                                           compare=[1, 4]))
        self.work.execute('assemble', {'survey': 'creek'})
        audit = self.work.execute('station-audit', {'survey': 'creek', 'station': 'upstream'})
        self.assertEqual(audit['missing_ranges'], [[2, 3]])
        fit = self.work.execute('fit', {'survey': 'creek', 'lags': [1, 2, 3], 'run': 'broad'})
        self.assertEqual(fit['omitted_minutes'], [1, 2])

    def test_identical_redelivery_is_idempotent_but_conflicts_are_rejected(self):
        self.feed()
        again = packet(FRAGMENTS['fragments'][3])
        self.assertFalse(self.work.execute('ingest', again)['created'])
        changed = deepcopy(again)
        changed['readings'] = [[3, 6], [4, 0]]
        with self.assertRaisesRegex(Collision, 'already delivered with different readings'):
            self.work.execute('ingest', changed)
        other = packet({'station': 'upstream', 'fragment': 'rival', 'readings': [[1, 99]]})
        with self.assertRaisesRegex(Collision, 'conflicting redelivered levels'):
            self.work.execute('ingest', other)
        self.work.execute('assemble', {'survey': 'creek'})
        self.assertEqual(self.work.execute('worksheet', {'survey': 'creek'}), FULL)

    def test_conflict_after_assembly_never_creates_a_new_level(self):
        self.feed()
        self.work.execute('assemble', {'survey': 'creek'})
        with self.assertRaisesRegex(Collision, 'conflicts with the assembled worksheet'):
            self.work.execute('ingest', packet({'station': 'downstream', 'fragment': 'late',
                                                'readings': [[5, 9]]}))
        self.assertEqual(self.work.execute('worksheet', {'survey': 'creek'}), FULL)
        # consistent late delivery remains a no-op replay
        self.assertFalse(self.work.execute('ingest', packet(FRAGMENTS['fragments'][0]))['created'])

    def test_compare_range_and_station_names_are_pinned(self):
        self.feed()
        with self.assertRaisesRegex(Collision, 'compare range'):
            self.work.execute('ingest', packet(FRAGMENTS['fragments'][0], compare=[1, 5]))
        bad = packet({'station': 'weir', 'fragment': 'x', 'readings': [[1, 1]]})
        with self.assertRaisesRegex(ValueError, 'upstream or downstream'):
            self.work.execute('ingest', bad)
        with self.assertRaisesRegex(ValueError, 'at least one reading'):
            self.work.execute('ingest', packet({'station': 'upstream', 'fragment': 'empty', 'readings': []}))

    def test_recut_fragments_produce_the_same_fit_evidence_as_the_full_sheet(self):
        self.feed()
        self.work.execute('assemble', {'survey': 'creek'})
        fragment_fit = self.work.execute('fit', {'survey': 'creek', 'lags': [3, 1, 2], 'run': 'pieces'})
        other = Workbench(self.location.with_name('other.json'))
        other.execute('load', FULL)
        full_fit = other.execute('fit', {'survey': 'creek', 'lags': [3, 1, 2], 'run': 'whole'})
        self.assertEqual(fragment_fit['fingerprint'], full_fit['fingerprint'])
        self.assertEqual(fragment_fit['scores'], full_fit['scores'])
        self.assertEqual(fragment_fit['winners'], [2])

    def test_v1_notebook_is_upgraded_with_an_intake_section(self):
        document = empty_document()
        document['format'] = 'reachlag-notebook-1'
        del document['intake']
        upgraded = assert_format(document)
        self.assertEqual(upgraded['format'], 'reachlag-notebook-2')
        self.assertEqual(upgraded['intake'], {})
        with self.assertRaises(NotebookFormat):
            assert_format({'format': 'reachlag-notebook-3'})
