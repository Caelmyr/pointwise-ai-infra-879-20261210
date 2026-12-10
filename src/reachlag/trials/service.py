"""Compare real scores for partition order and changes of clock origin or gauge units."""
from random import Random
from time import perf_counter

from ..gauges.service import decode_sheet
from ..lagfit.service import compare
from ._sampling import assemble, clock_and_unit_transform, perturb, split, workbook


def score(sheet):
    return compare(decode_sheet(sheet), (1, 2, 3)).evidence()


def bench(conf):
    conf.verify()
    generated = workbook(conf.size, conf.seed)
    stations = [split(records, conf.cut) for records in (generated.upstream, generated.downstream)]
    started = perf_counter()
    result = score(generated.sheet(*map(assemble, stations)))
    return {
        'minutes': conf.size,
        'packets': [len(parts) for parts in stations],
        'tail_lengths': [len(parts[-1]) for parts in stations],
        'elapsed_seconds': perf_counter() - started,
        'result': result,
    }


def fuzz(conf):
    conf.verify()
    rng = Random(conf.seed)
    for trial in range(conf.repeat):
        generated = workbook(conf.size, rng.randrange(2**32))
        initial = generated.sheet(generated.upstream, generated.downstream)
        scored = score(initial)
        shuffled = generated.sheet(*[
            perturb(split(records, rng.randrange(1, conf.cut + 1)), rng)
            for records in (generated.upstream, generated.downstream)
        ])
        if score(shuffled) != scored:
            return {'ok': False, 'trial': trial, 'failure': 'packet order', 'seed': conf.seed}
        origin, scale = rng.randrange(100), rng.randrange(1, 8)
        adjusted = score(clock_and_unit_transform(initial, origin, scale))
        if scored['winners'] != adjusted['winners']:
            return {'ok': False, 'trial': trial, 'failure': 'scale or origin', 'seed': conf.seed}
        for before, after in zip(scored['scores'], adjusted['scores']):
            if before['squared_error'] * scale**2 != after['squared_error']:
                return {'ok': False, 'trial': trial, 'failure': 'energy scaling', 'seed': conf.seed}
    return {'ok': True, 'trials': conf.repeat, 'seed': conf.seed}


def clock_check(conf, offset, factor):
    """Check the actual integer metric on a rewritten station export."""
    from ..gauges.contracts import number

    conf.verify()
    number(offset, 'clock offset', 0, 1000)
    number(factor, 'gauge factor', 1, 800)
    generated = workbook(conf.size, conf.seed)
    worksheet = generated.sheet(generated.upstream, generated.downstream)
    before = score(worksheet)
    after = score(clock_and_unit_transform(worksheet, offset, factor))
    pairs = []
    for old, new in zip(before['scores'], after['scores']):
        origin_shifted = all(a + offset == b for a, b in zip(old['minutes'], new['minutes']))
        pairs.append({
            'lag': old['lag'],
            'before_energy': old['squared_error'],
            'after_energy': new['squared_error'],
            'expected_energy': old['squared_error'] * factor * factor,
            'same_pairs': old['pairs'] == new['pairs'] and origin_shifted,
        })
    return {
        'clock_offset': offset,
        'gauge_factor': factor,
        'same_winners': before['winners'] == after['winners'],
        'pairs': pairs,
    }


def cut_check(conf, widths):
    conf.verify()
    generated = workbook(conf.size, conf.seed)
    whole = score(generated.sheet(generated.upstream, generated.downstream))
    entries = []
    for width in widths:
        probe = type(conf)(conf.size, width, conf.seed, conf.repeat)
        measured = bench(probe)
        entries.append({
            'width': width,
            'packets': measured['packets'],
            'tail_lengths': measured['tail_lengths'],
            'same_evidence': measured['result'] == whole,
        })
    return {'steps': entries, 'winners': whole['winners']}


def omission_check(conf, minute):
    """Exercise shared-support deletion at a known downstream clock coordinate."""
    from ..gauges.contracts import number

    conf.verify()
    number(minute, 'removed minute', 12, conf.size + 11)
    generated = workbook(conf.size, conf.seed)
    upper, lower = generated.upstream, generated.downstream
    physical = [record for record in lower if record[0] != minute]
    normal = score(generated.sheet(upper, lower))
    missing = score(generated.sheet(upper, physical))
    return {
        'removed_minute': minute,
        'omitted_upstream_minutes': missing['omitted_minutes'],
        'baseline_pairs': normal['scores'][0]['pairs'],
        'remaining_pairs': [part['pairs'] for part in missing['scores']],
        'winners': missing['winners'],
    }
