"""Spurious scaling-action classifier (v2): an independent implementation used to check v1.

Works directly on the replica samples rather than on a list of actions: an action is any
sample whose value differs from the previous one, and its reversal is checked against every
later sample in (t0, t0 + T_r]. The demand condition is evaluated on a 1-second grid of the
scheduled rate, with run lengths measured by groupby. Shares no code with classify.py.
"""
import bisect
from itertools import groupby

T_R = 600
LOOKBACK = 120
THRESHOLD = 0.10
MIN_RUN_SECONDS = 60


def _rate(schedule, t):
    times = [point[0] for point in schedule]
    i = bisect.bisect_right(times, t)
    if i == 0:
        return schedule[0][1]
    if i == len(schedule):
        return schedule[-1][1]
    (t1, r1), (t2, r2) = schedule[i - 1], schedule[i]
    return r1 + (r2 - r1) * (t - t1) / (t2 - t1)


def _demand_changed(schedule, t0, t_r):
    start = t0 - LOOKBACK
    base = _rate(schedule, start)
    flags = [abs(_rate(schedule, start + k) - base) / base >= THRESHOLD
             for k in range(int(t_r + LOOKBACK) + 1)]
    longest = max((len(list(group)) for flag, group in groupby(flags) if flag), default=0)
    return longest - 1 >= MIN_RUN_SECONDS


def count_spurious_v2(samples, schedule, measured_start, measured_end, t_r=T_R):
    total = 0
    for i in range(1, len(samples)):
        t0, after = samples[i]
        before = samples[i - 1][1]
        if after == before or not (measured_start <= t0 < measured_end):
            continue
        later = [r for t, r in samples[i + 1:] if t0 < t <= t0 + t_r]
        if after > before:
            reversed_ = any(r <= before for r in later)
        else:
            reversed_ = any(r >= before for r in later)
        if reversed_ and not _demand_changed(schedule, t0, t_r):
            total += 1
    return total
