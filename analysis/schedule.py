"""Scheduled arrival rate lambda(t) for each load profile, as piecewise-linear breakpoints.

Breakpoints are (seconds from the start of k6, multiple of R) and mirror the stages in
load/<profile>.js: 5 min warm-up, 30 min measured phase, 10 min cool-down.
"""
PROFILES = {
    "sustained": [(0, 1), (2700, 1)],
    "ramp": [(0, 0.5), (300, 0.5), (900, 1), (2700, 1)],
    "burst": [(0, 1), (720, 1), (721, 2), (900, 2), (901, 1), (1200, 1), (1201, 2), (1380, 2),
              (1381, 1), (1560, 1), (1561, 2), (1740, 2), (1741, 1), (2700, 1)],
    "smoke": [(0, 1), (180, 1)],
    "realism": [(0, 1), (420, 1)],
    "verify": [(0, 2), (240, 2), (241, 1), (780, 1)],
}


def schedule(profile, rate, k6_start):
    """[(unix time, scheduled iterations per second), ...] for one run."""
    return [(k6_start + s, rate * f) for s, f in PROFILES[profile]]
