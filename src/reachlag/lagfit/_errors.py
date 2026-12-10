"""Join stations by absolute minute, then compare like-for-like evidence."""
from .contracts import Comparison, LagScore


def lookup(records):
    return {record.minute: record.height for record in records}


def pair_support(up, down, requested, lags):
    present = []
    excluded = []
    for minute in requested:
        if minute in up and all(minute + lag in down for lag in lags):
            present.append(minute)
        else:
            excluded.append(minute)
    return tuple(present), tuple(excluded)


def residuals(up, down, common, lag):
    for minute in common:
        yield minute, down[minute + lag] - up[minute]


def summarize(lag, rows, common):
    sq = bias = 0
    for _, residual in rows:
        sq += residual * residual
        bias += residual
    return LagScore(lag, sq, bias, len(common), common)


def compare(sheet, lags):
    upstream = lookup(sheet.upstream)
    downstream = lookup(sheet.downstream)
    range_ = range(sheet.first, sheet.last + 1)
    common, omitted = pair_support(upstream, downstream, range_, lags)
    series = tuple(summarize(lag, residuals(upstream, downstream, common, lag), common) for lag in lags)
    return Comparison(sheet.key, sheet.first, sheet.last, series, omitted)


def audit_pairs(sheet, lag, common):
    up = lookup(sheet.upstream)
    down = lookup(sheet.downstream)
    return [
        {'up_minute': minute, 'down_minute': minute + lag, 'upstream': up[minute],
         'downstream': down[minute + lag], 'residual': residual}
        for minute, residual in residuals(up, down, common, lag)
    ]
