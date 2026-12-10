"""Convert qualifying upstream readings into actual intake occupation times."""
from ..gauges.service import samples


def above_threshold(raw, threshold):
    readings = samples(raw, 'forecast')
    return tuple((record.minute, record.height) for record in readings if record.height >= threshold)


def join_periods(periods):
    joined = []
    for start, end in sorted(periods):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(joined[-1][1], end))
        else:
            joined.append((start, end))
    return tuple(joined)


def project(observations, lag, hold):
    return join_periods((minute + lag, minute + lag + hold) for minute, _ in observations)


def diff(left, right):
    """Return portions of left without any overlap with a right-side period."""
    sections = []
    for first, end in left:
        start = first
        for lower, upper in right:
            if lower >= end:
                break
            if start < lower:
                sections.append([start, lower])
            start = max(start, upper)
            if start >= end:
                break
        if start < end:
            sections.append([start, end])
    return sections


def minutes(periods):
    return sum(end - start for start, end in periods)


def overlap_minutes(first, second):
    overlap = 0
    for local_start, local_end in first:
        for other_start, other_end in second:
            if other_start >= local_end:
                break
            overlap += max(0, min(local_end, other_end) - max(local_start, other_start))
    return overlap
