import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from classify import count_spurious  # noqa: E402
from classify_check import count_spurious_v2  # noqa: E402

FLAT = [(0, 10.0), (10000, 10.0)]
CASES = [
    ([(100, 3), (200, 4), (300, 5), (400, 3)], FLAT, 2),
    ([(100, 3), (200, 4), (300, 3), (400, 4), (500, 3)], FLAT, 3),
    ([(100, 3), (200, 5), (400, 3)], FLAT, 1),
    ([(100, 3), (200, 5), (400, 4)], FLAT, 0),
    ([(100, 3), (200, 4), (800, 3)], FLAT, 1),
    ([(100, 3), (200, 4), (801, 3)], FLAT, 0),
    ([(100, 4), (200, 3), (400, 4)], FLAT, 1),
    ([(100, 3), (1050, 4), (1300, 3)], [(0, 10.0), (1000, 10.0), (1001, 12.0), (10000, 12.0)], 0),
    ([(100, 3), (1050, 4), (1300, 3)],
     [(0, 10.0), (1000, 10.0), (1001, 12.0), (1040, 12.0), (1041, 10.0), (10000, 10.0)], 1),
]


def with_start(points):
    return [(0, points[0][1])] + points


class ClassifierAgreementTests(unittest.TestCase):
    def test_v2_matches_methodology_cases(self):
        for points, schedule, expected in CASES:
            self.assertEqual(count_spurious_v2(with_start(points), schedule, 0, 10000), expected, points)

    def test_v1_and_v2_agree_on_random_histories(self):
        rng = random.Random(20261105)
        for _ in range(2000):
            t, r, samples = 0, 3, [(0, 3)]
            for _ in range(rng.randint(5, 60)):
                t += rng.choice([15, 15, 15, 30, 60, 300, 600])
                r = max(3, min(8, r + rng.choice([-2, -1, 0, 0, 0, 1, 2])))
                samples.append((t, r))
            schedule = [(0, 10.0)]
            for k in range(rng.randint(0, 4)):
                at = rng.randint(1, max(2, t))
                schedule.append((max(at, schedule[-1][0] + 1), rng.choice([8.0, 9.5, 10.0, 11.5, 20.0])))
            schedule.append((schedule[-1][0] + 20000, schedule[-1][1]))
            start, end = sorted((rng.randint(0, t), rng.randint(0, t + 1)))
            self.assertEqual(count_spurious(samples, schedule, start, end),
                             count_spurious_v2(samples, schedule, start, end), (samples, schedule))


if __name__ == "__main__":
    unittest.main()
