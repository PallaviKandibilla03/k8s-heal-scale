import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stats import hodges_lehmann, holm, margin_met, median_iqr, rank_biserial, signed_rank_test  # noqa: E402


class StatsTests(unittest.TestCase):
    def test_all_positive_ten_pairs_gives_smallest_two_sided_p(self):
        p, n, _, _ = signed_rank_test(list(range(1, 11)))
        self.assertEqual(n, 10)
        self.assertAlmostEqual(p, 2 / 1024)

    def test_zero_differences_are_dropped(self):
        p, n, _, _ = signed_rank_test([0, 0, 1, 2, 3])
        self.assertEqual(n, 3)
        self.assertAlmostEqual(p, 2 / 8)

    def test_all_zero_differences_give_no_test(self):
        p, n, _, _ = signed_rank_test([0] * 10)
        self.assertEqual(n, 0)
        self.assertNotEqual(p, p)

    def test_tied_ranks_enumerated_by_hand(self):
        # |d| = 1,1,1,2 -> average ranks 2,2,2,4; T_obs = 6; 8 of 16 sign patterns have |T| >= 6
        p, n, t, _ = signed_rank_test([1, 1, -1, 2])
        self.assertEqual((n, t), (4, 6))
        self.assertAlmostEqual(p, 8 / 16)

    def test_holm_example(self):
        adjusted = holm([0.01, 0.04, 0.03, 0.005])
        for a, e in zip(adjusted, [0.03, 0.06, 0.06, 0.02]):
            self.assertAlmostEqual(a, e)

    def test_rank_biserial_all_positive_is_one(self):
        self.assertAlmostEqual(rank_biserial([3, 1, 2]), 1.0)

    def test_hodges_lehmann_estimate(self):
        self.assertEqual(hodges_lehmann([1, 2, 3])[0], 2)

    def test_hodges_lehmann_ci_n10_uses_9th_and_47th_walsh_average(self):
        d = [1.5, -0.2, 3.1, 0.4, 2.2, -1.0, 0.9, 4.0, 1.1, 2.6]
        walsh = sorted((d[i] + d[j]) / 2 for i in range(10) for j in range(i, 10))
        _, lower, upper = hodges_lehmann(d)
        self.assertEqual((lower, upper), (walsh[8], walsh[46]))

    def test_margin_upper_and_lower(self):
        met, bound, limit = margin_met("recovery_s", [1.0] * 10, 10.0)
        self.assertTrue(met)
        self.assertEqual(limit, 15.0)
        met, _, _ = margin_met("success_pct", [-1.0] * 10, 100.0)
        self.assertFalse(met)

    def test_median_iqr(self):
        self.assertEqual(median_iqr([1, 2, 3, 4, 5]), (3, 2))


if __name__ == "__main__":
    unittest.main()
