"""Spurious scaling-action classifier (v1).

Uses only each Deployment's HPA desired-replica history r(t) and the scheduled arrival
rate lambda(t), following the definitions in Methodology Section 2.2:
  - scaling action: a change in desired replicas
  - reversal: scale-up n -> n+k at t0 is reversed if r(t) <= n for some t in (t0, t0 + T_r];
    scale-down symmetric (r(t) >= n); only full reversals count
  - sustained demand change: within [t0 - 120 s, t0 + T_r], lambda(t) differs from
    lambda(t0 - 120 s) by >= 10% for >= 60 consecutive seconds
  - spurious: reversed and no sustained demand change
Every action is assessed independently, including actions that reverse earlier actions.
"""
from dataclasses import dataclass

T_R = 600
LOOKBACK = 120
DEMAND_CHANGE = 0.10
DEMAND_MIN_SECONDS = 60


@dataclass(frozen=True)
class Action:
    t: float
    before: int
    after: int

    @property
    def up(self):
        return self.after > self.before


def actions_from_series(samples):
    """samples: [(t, replicas), ...] sorted by t. Returns one Action per change."""
    return [Action(t, r_prev, r)
            for (_, r_prev), (t, r) in zip(samples, samples[1:]) if r != r_prev]


def reversal_time(action, actions, t_r=T_R):
    """Time of the first later action that fully reverses `action` within T_r, else None."""
    for later in actions:
        if later.t <= action.t:
            continue
        if later.t > action.t + t_r:
            return None
        if action.up and later.after <= action.before:
            return later.t
        if not action.up and later.after >= action.before:
            return later.t
    return None


def rate_at(schedule, t):
    """Scheduled rate at time t from a piecewise-linear schedule [(t, rate), ...]."""
    if t <= schedule[0][0]:
        return schedule[0][1]
    for (t1, r1), (t2, r2) in zip(schedule, schedule[1:]):
        if t1 <= t <= t2:
            return r2 if t2 == t1 else r1 + (r2 - r1) * (t - t1) / (t2 - t1)
    return schedule[-1][1]


def sustained_demand_change(schedule, t0, t_r=T_R):
    """True if the rate differs from its value at t0 - 120 s by >= 10% for >= 60 s."""
    start = t0 - LOOKBACK
    base = rate_at(schedule, start)
    run = 0
    t = start
    while t <= t0 + t_r:
        if abs(rate_at(schedule, t) - base) / base >= DEMAND_CHANGE:
            run += 1
            if run - 1 >= DEMAND_MIN_SECONDS:
                return True
        else:
            run = 0
        t += 1
    return False


def classify(samples, schedule, t_r=T_R):
    """Label every action: not_reversed, reversed_with_demand_change or spurious."""
    actions = actions_from_series(samples)
    labelled = []
    for a in actions:
        if reversal_time(a, actions, t_r) is None:
            label = "not_reversed"
        elif sustained_demand_change(schedule, a.t, t_r):
            label = "reversed_with_demand_change"
        else:
            label = "spurious"
        labelled.append((a, label))
    return labelled


def count_spurious(samples, schedule, measured_start, measured_end, t_r=T_R):
    """Spurious actions whose time falls in [measured_start, measured_end)."""
    return sum(1 for a, label in classify(samples, schedule, t_r)
               if label == "spurious" and measured_start <= a.t < measured_end)
