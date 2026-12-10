"""River reach warning notebook for field operators."""
import argparse
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .dispatch.service import printer_rows
from .gateway._requests import decode_document
from .gateway.service import listen
from .trials.contracts import Settings
from .trials.service import bench, clock_check, cut_check, fuzz, omission_check
from .workspace import PORT, Workbench, demonstration


def options():
    command = argparse.ArgumentParser(prog='reachlag', description='Compare paired gauges and prepare intake warning shifts.')
    actions = command.add_subparsers(dest='operation', required=True)
    demo = actions.add_parser('demo')
    demo.add_argument('--state', type=Path)
    server = actions.add_parser('serve')
    server.add_argument('--state', type=Path, required=True)
    server.add_argument('--host', default='127.0.0.1')
    server.add_argument('--port', type=int, default=PORT)
    for probe in ('bench', 'fuzz', 'clock-check', 'cut-check', 'omission-check'):
        suite = actions.add_parser(probe)
        suite.add_argument('--size', type=int, default=121)
        suite.add_argument('--batch-size', type=int, default=13)
        suite.add_argument('--seed', type=int, default=71)
        suite.add_argument('--repeat', type=int, default=10)
    actions.choices['clock-check'].add_argument('--offset', type=int, default=37)
    actions.choices['clock-check'].add_argument('--factor', type=int, default=4)
    actions.choices['cut-check'].add_argument('widths', nargs='+', type=int)
    actions.choices['omission-check'].add_argument('--minute', type=int, default=13)
    ticket = actions.add_parser('print-shift')
    ticket.add_argument('--state', type=Path, required=True)
    ticket.add_argument('--assignment', required=True)
    ticket.add_argument('--output', type=Path, required=True)
    for rule in Workbench.endpoints:
        child = actions.add_parser(rule.name)
        child.add_argument('--state', type=Path, required=True)
        argument = child.add_mutually_exclusive_group()
        argument.add_argument('--input', type=Path)
        argument.add_argument('--json', default='{}')
    return command


def run(selection):
    action = selection.operation
    if action == 'demo':
        if selection.state:
            return demonstration(Workbench(selection.state))
        with TemporaryDirectory() as directory:
            return demonstration(Workbench(Path(directory) / 'warnings.json'))
    if action in ('bench', 'fuzz', 'clock-check', 'cut-check', 'omission-check'):
        settings = Settings(selection.size, selection.batch_size, selection.seed, selection.repeat)
        if action == 'clock-check':
            return clock_check(settings, selection.offset, selection.factor)
        if action == 'omission-check':
            return omission_check(settings, selection.minute)
        if action == 'cut-check':
            return cut_check(settings, selection.widths)
        return bench(settings) if action == 'bench' else fuzz(settings)
    workbench = Workbench(selection.state)
    if action == 'serve':
        return listen(workbench, selection.host, selection.port)
    if action == 'print-shift':
        return print_shift(workbench, selection)
    payload = selection.input.read_text(encoding='utf-8') if selection.input else selection.json
    return workbench.execute(action, decode_document(payload))



def print_shift(workbench, selection):
    destination = selection.output
    if destination.resolve() == selection.state.resolve():
        raise ValueError('printer destination matches the notebook')
    rows = printer_rows(workbench.store.snapshot(), {'assignment': selection.assignment})
    with destination.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(('gate', 'minute', 'action', 'assignment', 'operator', 'sha256'))
        writer.writerows(rows)
    return {'file': str(destination), 'rows': len(rows), 'assignment': selection.assignment}


def main(argv=None):
    try:
        result = run(options().parse_args(argv))
    except (OSError, ValueError) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    if result is not None:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
