import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from classify import count_spurious  # noqa: E402

FLAT = [(0, 10.0), (10000, 10.0)]
START, END = 0, 10000


def series(*points):
    """points: (t, replicas) pairs; a sample at t=0 with the first value is added."""
    return [(0, points[0][1])] + list(points)


class ClassifierTests(unittest.TestCase):
    def test_methodology_example_3_4_5_3_counts_two(self):
        s = series((100, 3), (200, 4), (300, 5), (400, 3))
        self.assertEqual(count_spurious(s, FLAT, START, END), 2)

    def test_oscillation_counts_each_reversed_action(self):
        s = series((100, 3), (200, 4), (300, 3), (400, 4), (500, 3))
        self.assertEqual(count_spurious(s, FLAT, START, END), 3)

    def test_full_reversal_counts_one(self):
        s = series((100, 3), (200, 5), (400, 3))
        self.assertEqual(count_spurious(s, FLAT, START, END), 1)

    def test_partial_reversal_not_counted(self):
        s = series((100, 3), (200, 5), (400, 4))
        self.assertEqual(count_spurious(s, FLAT, START, END), 0)

    def test_reversal_exactly_at_t_r_counts(self):
        s = series((100, 3), (200, 4), (800, 3))
        self.assertEqual(count_spurious(s, FLAT, START, END), 1)

    def test_reversal_after_t_r_not_counted(self):
        s = series((100, 3), (200, 4), (801, 3))
        self.assertEqual(count_spurious(s, FLAT, START, END), 0)

    def test_scale_down_reversal_counts_one(self):
        s = series((100, 4), (200, 3), (400, 4))
        self.assertEqual(count_spurious(s, FLAT, START, END), 1)

    def test_sustained_demand_change_excludes_action(self):
        step = [(0, 10.0), (1000, 10.0), (1001, 12.0), (10000, 12.0)]
        s = series((100, 3), (1050, 4), (1300, 3))
        self.assertEqual(count_spurious(s, step, START, END), 0)

    def test_short_demand_blip_does_not_excuse(self):
        blip = [(0, 10.0), (1000, 10.0), (1001, 12.0), (1040, 12.0), (1041, 10.0), (10000, 10.0)]
        s = series((100, 3), (1050, 4), (1300, 3))
        self.assertEqual(count_spurious(s, blip, START, END), 1)

    def test_action_outside_measured_phase_not_counted(self):
        s = series((100, 3), (200, 4), (400, 3))
        self.assertEqual(count_spurious(s, FLAT, 300, END), 0)


if __name__ == "__main__":
    unittest.main()
