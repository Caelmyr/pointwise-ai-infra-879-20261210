from contextlib import redirect_stdout, redirect_stderr
import csv
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from reachlag.__main__ import main


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'


class TestWorkshopCLI(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.notebook = Path(directory.name) / 'workday.json'

    def do(self, operation, option=None, *, status=0, state=True):
        line = [operation]
        if state:
            line += ['--state', str(self.notebook)]
        if isinstance(option, dict):
            line += ['--json', json.dumps(option)]
        elif isinstance(option, str):
            line += ['--input', str(EXAMPLES / option)]
        elif option:
            line.extend(option)
        reply = StringIO()
        fault = StringIO()
        with redirect_stdout(reply), redirect_stderr(fault):
            returned = main(line)
        self.assertEqual(returned, status, fault.getvalue())
        return json.loads((reply if status == 0 else fault).getvalue())

    def test_outstanding_fit_and_handover_independently_read_after_workbench_restart(self):
        run = self.do('demo')
        self.assertEqual(run['worksheet']['coverage']['downstream']['recorded'], 6)
        self.assertEqual(run['fit']['winners'], [2])
        deliver = self.do('handover', {'assignment':'morning'})
        self.assertEqual(deliver['accepted'], run['receipt']['accepted'])
        source = self.do('trace', {'assignment': 'morning'})
        self.assertEqual(source['reservation']['periods'], [[12, 14]])
        self.assertEqual(source['plan']['digest'], run['assignment']['digest'])
        self.assertEqual(source['comparison']['scores'][1]['signed_error'], 0)
        self.assertEqual(source['comparison']['scores'][1]['squared_error'], 0)
        self.assertEqual(source['receipt']['operator'], 'miao')

    def test_printer_exports_the_actual_accepted_shift_in_new_process(self):
        demonstration = self.do('demo')
        output = self.notebook.with_name('sent.csv')
        environment = {**os.environ, 'PYTHONPATH': str(ROOT/'src'), 'PYTHONDONTWRITEBYTECODE':'1'}
        printed = subprocess.run([
            sys.executable, '-m', 'reachlag', 'print-shift', '--state', str(self.notebook),
            '--assignment', 'morning', '--output', str(output),
        ], cwd=ROOT, env=environment, capture_output=True, text=True, timeout=5)
        self.assertEqual(printed.returncode, 0, printed.stderr)
        self.assertEqual(json.loads(printed.stdout)['rows'], 2)
        with output.open(newline='', encoding='utf-8') as stream:
            first, second = list(csv.DictReader(stream))
        self.assertEqual((first['minute'], first['action']), ('12', 'retain'))
        self.assertEqual((second['minute'], second['action']), ('14', 'release'))
        for move in (first, second):
            self.assertEqual(move['gate'], 'lower')
            self.assertEqual(move['operator'], 'miao')
            self.assertEqual(move['sha256'], demonstration['assignment']['digest'])
        already = self.do('print-shift', ['--assignment','morning','--output',str(output)], status=2)
        self.assertIn('File exists', already['error'])

    def test_tied_sample_cannot_actuate_gate_and_retains_previous_receipt(self):
        passed = self.do('demo')
        self.do('load', 'flatbank.json')
        tied = self.do('fit', 'fit-flatbank.json')
        self.assertEqual(tied['omitted_minutes'], [])
        self.assertEqual(tied['winners'], [1, 3])
        self.assertEqual([row['squared_error'] for row in tied['scores']], [16, 16])
        self.assertEqual([row['minutes'] for row in tied['scores']], [[1, 2, 3, 4]] * 2)
        denied = self.do('reserve', 'reserve-flatbank.json', status=2)
        self.assertIn('unique supported travel time', denied['error'])
        boundary = self.do('inventory')
        self.assertEqual(boundary['comparisons'], ['flat', 'spring'])
        self.assertEqual(boundary['reservations'], ['first-warning'])
        self.assertEqual(boundary['accepted_assignments'], ['morning'])
        current = self.do('handover', {'assignment':'morning'})
        self.assertEqual(current['accepted'], passed['receipt']['accepted'])

    def test_overlap_preview_correctly_reports_free_and_used_minutes(self):
        self.do('demo')
        result = self.do('planned-range', {'reservation': 'first-warning', 'start': 11, 'end': 15})
        self.assertEqual(result['occupation'], [[12, 14]])
        self.assertEqual(result['free'], [[11, 12], [14, 15]])
        self.assertEqual(result['occupied_minutes'], 2)
        result = self.do('planned-range', {'reservation': 'first-warning', 'start': 13, 'end': 16})
        self.assertEqual(result['occupation'], [[13,14]])
        self.assertEqual(result['free'], [[14,16]])
        self.assertEqual(result['free_minutes'], 2)
        result = self.do('peak-audit', {'reservation': 'first-warning'})
        self.assertEqual(result['peaks'], [
            {'peak_minute':10,'peak_height':14,'arrival':12,'release':14,'period_index':0},
        ])

    def test_worksheet_coverage_is_visible_before_using_a_single_winner(self):
        self.do('load','gapped.json')
        assessment = self.do('station-audit', {'survey':'gapped','station':'upstream'})
        self.assertEqual(assessment['missing_ranges'], [[2,3]])
        self.assertEqual(assessment['measured_ranges'], [[1,2],[3,5]])
        self.assertEqual(assessment['largest_step'], {'from':3,'to':4,'change':-5})
        broad = self.do('fit', {'survey':'gapped','lags':[1,2,3],'run':'broad'})
        narrowed = self.do('fit', {'survey':'gapped','lags':[2,3],'run':'narrowed'})
        self.assertEqual(broad['omitted_minutes'], [1,2])
        self.assertEqual(narrowed['omitted_minutes'], [2])
        change = self.do('compare-runs', {'base':'broad','other':'narrowed'})
        self.assertEqual(change['removed_lags'], [1])
        self.assertEqual([item['added_minutes'] for item in change['shared_lags']], [[1], [1]])
        self.assertEqual(change['shared_lags'][0]['squared_error_delta'], 0)

    def test_cli_compares_many_cuts_and_invalid_runner_without_state(self):
        compared = self.do('cut-check', ['--size','11','1','7','50'], state=False)
        self.assertEqual(compared['winners'], [2])
        self.assertTrue(all(step['same_evidence'] for step in compared['steps']))
        self.assertEqual(compared['steps'][1]['tail_lengths'], [4,6])
        error = self.do('bench', ['--size','0'], state=False, status=2)
        self.assertIn('minutes must be an integer', error['error'])
        self.assertFalse(self.notebook.exists())

    def test_second_run_with_different_lag_does_not_retime_prior_shift(self):
        first = self.do('demo')
        self.do('fit', {'survey':'creek','lags':[1], 'run':'alternate'})
        next_ = self.do('reserve', {
            'reservation':'alternative','run':'alternate','threshold':10,'hold_minutes':2,'readings':[[10,14]],
        })
        self.assertEqual(next_['periods'], [[11,13]])
        confirmation = self.do('trace', {'assignment':'morning'})
        self.assertEqual(confirmation['reservation']['periods'], [[12,14]])
        self.assertEqual(confirmation['comparison']['fingerprint'], first['fit']['fingerprint'])
        self.assertEqual(confirmation['plan']['digest'], first['assignment']['digest'])
        action = self.do('assign', {'assignment':'next','reservation':'alternative','gate':'east'})
        self.assertNotEqual(action['digest'], first['assignment']['digest'])
        self.assertEqual(self.do('gate-plan', {'gate':'east'})['assignments'][0]['actions'][0]['minute'],11)
        self.assertEqual(self.do('gate-plan', {'gate':'lower'})['assignments'][0]['actions'][0]['minute'],12)

    def test_duplicate_payload_and_forecast_deadline_fail_without_touching_notebook(self):
        start = self.do('demo')
        original = self.notebook.read_bytes()
        bad = self.do('load', ['--json','{"survey":"first","survey":"injected"}'], status=2)
        self.assertIn('appears more than once', bad['error'])
        output = self.do('accept', {
            'assignment':'morning','operator':'miao','observed_minute':13,'digest':start['assignment']['digest'],
        }, status=2)
        self.assertIn('missed gate entry', output['error'])
        self.assertEqual(original, self.notebook.read_bytes())
        accepted = self.do('handover', {'assignment':'morning'})
        self.assertEqual(accepted['accepted']['observed_minute'], 11)

    def test_query_routes_notebook_is_case_sensitive_about_gates_and_assignments(self):
        self.do('demo')
        warning = self.do('gate-plan', {'gate':'low-er'})
        self.assertEqual(warning['assignments'], [])
        wrong = self.do('handover',{'assignment':'Morning'},status=2)
        self.assertEqual(wrong['error'], 'invalid assignment')
        correct = self.do('handover', {'assignment':'morning'})
        self.assertEqual(correct['plan']['gate'], 'lower')
        self.assertEqual(correct['plan']['basis'], self.do('trace', {'assignment':'morning'})['comparison']['fingerprint'])

    def test_empty_shift_slice_excludes_an_earlier_release(self):
        self.do('demo')
        actual = self.do('shift-slice', {'gate':'lower','first':15,'last':17})
        self.assertEqual(actual['actions'], [])
        self.assertEqual(actual['range'], [15,17])
        boundary = self.do('shift-slice', {'gate':'lower','first':14,'last':14})
        self.assertEqual(boundary['actions'][0]['action'], 'release')
        self.assertEqual(boundary['actions'][0]['operator'], 'miao')

    def test_independent_fragments_rebuild_the_same_evidence_as_the_full_sheet(self):
        fragments = json.loads((EXAMPLES / 'creek-fragments.json').read_text(encoding='utf-8'))
        pieces = list(reversed(fragments['fragments']))
        for index, piece in enumerate(pieces):
            reply = self.do('ingest', {
                'survey': 'creek', 'compare': fragments['compare'],
                'station': piece['station'], 'fragment': piece['fragment'], 'readings': piece['readings'],
            })
            self.assertTrue(reply['created'])
            self.assertEqual(reply['status']['fragment_count'], index + 1)
        replayed = self.do('ingest', {
            'survey': 'creek', 'compare': fragments['compare'], **pieces[0],
        })
        self.assertFalse(replayed['created'])
        assembled = self.do('assemble', {'survey': 'creek'})
        self.assertEqual(assembled['coverage']['upstream']['recorded'], 4)
        fragment_fit = self.do('fit', {'survey': 'creek', 'lags': [3, 1, 2], 'run': 'pieces'})
        self.assertEqual(fragment_fit['winners'], [2])
        self.assertEqual(fragment_fit['scores'][1]['squared_error'], 0)
        self.assertEqual(fragment_fit['scores'][1]['minutes'], [1, 2, 3, 4])
        full = self.do('load', 'creek.json')
        self.assertFalse(full['created'])
        whole_fit = self.do('fit', {'survey': 'creek', 'lags': [3, 1, 2], 'run': 'whole'})
        self.assertEqual(whole_fit['fingerprint'], fragment_fit['fingerprint'])

    def test_conflicting_redelivery_is_refused_without_inventing_a_level(self):
        fragments = json.loads((EXAMPLES / 'creek-fragments.json').read_text(encoding='utf-8'))
        for piece in fragments['fragments']:
            self.do('ingest', {'survey': 'creek', 'compare': fragments['compare'], **piece})
        rival = {'survey': 'creek', 'compare': fragments['compare'],
                 'station': 'upstream', 'fragment': 'rival', 'readings': [[1, 99]]}
        denied = self.do('ingest', rival, status=2)
        self.assertIn('conflicting redelivered levels', denied['error'])
        self.do('assemble', {'survey': 'creek'})
        self.assertEqual(self.do('worksheet', {'survey': 'creek'}),
                         json.loads((EXAMPLES / 'creek.json').read_text(encoding='utf-8')))

    def test_flatbank_pending_and_cover_reservations_show_actual_commitment(self):
        self.do('demo')
        fragments = json.loads((EXAMPLES / 'flatbank-fragments.json').read_text(encoding='utf-8'))
        for piece in fragments['fragments']:
            self.do('ingest', {'survey': 'flatbank', 'compare': fragments['compare'], **piece})
        self.do('assemble', {'survey': 'flatbank'})
        fit = self.do('fit', 'fit-flatbank.json')
        self.assertEqual(fit['winners'], [1, 3])
        pending_input = {**json.loads((EXAMPLES / 'reserve-flatbank.json').read_text(encoding='utf-8')),
                         'reservation': 'flat-pending', 'policy': 'conditional'}
        pending = self.do('reserve', pending_input)
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual([w['periods'] for w in pending['candidate_windows']], [[[11, 13]], [[13, 15]]])
        blocked = self.do('assign', {'assignment': 'wait', 'reservation': 'flat-pending', 'gate': 'lower'}, status=2)
        self.assertIn('waiting for wave-front evidence', blocked['error'])
        cover_input = {**json.loads((EXAMPLES / 'reserve-flatbank.json').read_text(encoding='utf-8')),
                       'reservation': 'flat-cover', 'policy': 'cover'}
        cover = self.do('reserve', cover_input)
        self.assertEqual(cover['periods'], [[11, 15]])
        self.do('assign', {'assignment': 'cover-shift', 'reservation': 'flat-cover', 'gate': 'lower'})
        reopened = self.do('handover', {'assignment': 'morning'})
        self.assertEqual(reopened['accepted']['operator'], 'miao')
        self.assertEqual([(i['minute'], i['action']) for i in reopened['plan']['instructions']],
                         [(12, 'retain'), (14, 'release')])
        waiting = self.do('reserve-audit', {'reservation': 'flat-pending'})
        self.assertEqual(waiting['waiting_arrivals'], [11, 13])
        self.assertFalse(waiting['actuatable'])

    def test_wave_front_confirmation_commits_exactly_one_conditional_window(self):
        fragments = json.loads((EXAMPLES / 'flatbank-fragments.json').read_text(encoding='utf-8'))
        for piece in fragments['fragments']:
            self.do('ingest', {'survey': 'flatbank', 'compare': fragments['compare'], **piece})
        self.do('assemble', {'survey': 'flatbank'})
        self.do('fit', 'fit-flatbank.json')
        self.do('reserve', {**json.loads((EXAMPLES / 'reserve-flatbank.json').read_text(encoding='utf-8')),
                            'reservation': 'flat-pending', 'policy': 'conditional'})
        for arrival in (10, 12):
            failure = self.do('confirm-reserve',
                              {'reservation': 'flat-pending', 'observed_arrival': arrival}, status=2)
            self.assertIn('no candidate wave-front', failure['error'])
        confirmed = self.do('confirm-reserve', {'reservation': 'flat-pending', 'observed_arrival': 13})
        self.assertEqual(confirmed['lag'], 3)
        self.assertEqual(confirmed['periods'], [[13, 15]])
        issued = self.do('assign', {'assignment': 'late-wave', 'reservation': 'flat-pending', 'gate': 'east'})
        self.assertEqual([(i['minute'], i['action']) for i in issued['instructions']],
                         [(13, 'retain'), (15, 'release')])
