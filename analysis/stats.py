"""Confirmatory statistics (Methodology 2.6), standard library only.

  signed_rank_test  two-sided Wilcoxon signed-rank test on paired differences: zero differences
                    are dropped (n reported), tied |differences| get average ranks, and the
                    p-value is exact, enumerating all 2^n sign assignments of the signed-rank sum
  holm              Holm step-down adjustment of a family of p-values
  rank_biserial     matched-pairs rank-biserial correlation (Kerby, 2014)
  hodges_lehmann    median of the Walsh averages with an exact 95% CI from the exact null
                    distribution of W+ for n pairs (Hodges and Lehmann, 1963)
  margin_met        pre-specified margins (Table 7), met only if the CI bound lies inside
  median_iqr        median and interquartile range
"""
import itertools
import math
import statistics


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def signed_rank_test(differences):
    """Returns (p, n, signed_rank_sum, total_rank_sum) over the non-zero differences."""
    d = [x for x in differences if x != 0]
    n = len(d)
    if n == 0:
        return float("nan"), 0, 0.0, 0.0
    ranks = _ranks([abs(x) for x in d])
    t_obs = sum(r if x > 0 else -r for x, r in zip(d, ranks))
    extreme = sum(1 for signs in itertools.product((1, -1), repeat=n)
                  if abs(sum(s * r for s, r in zip(signs, ranks))) >= abs(t_obs) - 1e-9)
    return extreme / 2 ** n, n, t_obs, sum(ranks)


def rank_biserial(differences):
    _, n, t, total = signed_rank_test(differences)
    return t / total if n else float("nan")


def holm(pvalues):
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def _w_plus_null_cdf(n):
    """P(W+ <= w) for w = 0..n(n+1)/2 under the null, for n untied pairs."""
    total = n * (n + 1) // 2
    counts = [1] + [0] * total
    for k in range(1, n + 1):
        for w in range(total, k - 1, -1):
            counts[w] += counts[w - k]
    cdf, running = [], 0
    for c in counts:
        running += c
        cdf.append(running / 2 ** n)
    return cdf


def hodges_lehmann(differences, alpha=0.05):
    """Returns (estimate, lower, upper) for the paired differences."""
    d = list(differences)
    n = len(d)
    walsh = sorted((d[i] + d[j]) / 2 for i in range(n) for j in range(i, n))
    estimate = statistics.median(walsh)
    cdf = _w_plus_null_cdf(n)
    c = max((w + 1 for w in range(len(cdf)) if cdf[w] <= alpha / 2), default=0)
    if c == 0:
        return estimate, -math.inf, math.inf
    return estimate, walsh[c - 1], walsh[len(walsh) - c]


MARGINS = {
    "recovery_s": ("upper", lambda c0: max(0.10 * c0, 15.0)),
    "p95_ms": ("upper", lambda c0: 0.10 * c0),
    "success_pct": ("lower", lambda c0: -0.5),
    "cost_per_1000": ("upper", lambda c0: 0.05 * c0),
}


def margin_met(metric, differences, c0_median):
    """Differences are mitigation minus C0 per block. Returns (met, bound, limit)."""
    side, limit_of = MARGINS[metric]
    _, lower, upper = hodges_lehmann(differences)
    limit = limit_of(c0_median)
    if side == "upper":
        return upper <= limit, upper, limit
    return lower >= limit, lower, limit


def median_iqr(values):
    q1, med, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return med, q3 - q1
