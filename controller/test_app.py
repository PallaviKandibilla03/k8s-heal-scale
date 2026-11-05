import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app import Tracker  # noqa: E402


def snap(desired, pods, uid="u1"):
    return {"frontend": {"desired": desired, "uid": uid, "pods": pods}}


READY3 = {"a": (True, False), "b": (True, False), "c": (True, False)}


def run(tracker, steps):
    events = []
    for t, s in steps:
        events += [dict(e, t=t) for e in tracker.step(t, s)]
    return events


def kinds(events):
    return [e["event"] for e in events]


class TrackerTests(unittest.TestCase):
    def test_pod_kill_opens_and_closes_after_60_s_recovered(self):
        steps = [(0, snap(3, READY3)),
                 (1, snap(3, {"a": (True, False), "b": (True, False)})),
                 (2, snap(3, {"a": (True, False), "b": (True, False), "d": (False, False)})),
                 (15, snap(3, {"a": (True, False), "b": (True, False), "d": (True, False)})),
                 (74, snap(3, {"a": (True, False), "b": (True, False), "d": (True, False)})),
                 (75, snap(3, {"a": (True, False), "b": (True, False), "d": (True, False)}))]
        events = run(Tracker(), steps)
        self.assertEqual(kinds(events), ["open", "close"])
        self.assertEqual(events[0]["pre_ready"], 3)
        self.assertEqual((events[1]["t"], events[1]["reason"]), (75, "recovered"))

    def test_container_kill_not_ready_opens(self):
        steps = [(0, snap(3, READY3)),
                 (1, snap(3, {"a": (False, False), "b": (True, False), "c": (True, False)}))]
        self.assertEqual(kinds(run(Tracker(), steps)), ["open"])

    def test_scale_down_does_not_open(self):
        four = dict(READY3, d=(True, False))
        steps = [(0, snap(4, four)),
                 (1, snap(3, dict(READY3, d=(True, True))))]
        events = run(Tracker(), steps)
        self.assertEqual(kinds(events), ["scale_down"])

    def test_deletion_seen_one_poll_after_desired_decrease_is_scale_down(self):
        four = dict(READY3, d=(True, False))
        steps = [(0, snap(4, four)), (1, snap(3, four)), (2, snap(3, READY3))]
        self.assertEqual(kinds(run(Tracker(), steps)), ["scale_down"])

    def test_more_pods_lost_than_desired_decrease_is_ambiguous(self):
        five = dict(READY3, d=(True, False), e=(True, False))
        steps = [(0, snap(5, five)), (1, snap(4, {"a": (True, False), "b": (True, False), "c": (True, False)}))]
        self.assertEqual(kinds(run(Tracker(), steps)), ["ambiguous"])

    def test_new_pod_from_scale_up_never_opens(self):
        steps = [(0, snap(3, READY3)),
                 (1, snap(4, dict(READY3, d=(False, False)))),
                 (20, snap(4, dict(READY3, d=(True, False))))]
        self.assertEqual(kinds(run(Tracker(), steps)), [])

    def test_window_closes_at_cap_if_not_recovered(self):
        two = {"a": (True, False), "b": (True, False)}
        steps = [(0, snap(3, READY3)), (1, snap(3, two)), (200, snap(3, two)), (301, snap(3, two))]
        events = run(Tracker(), steps)
        self.assertEqual(kinds(events), ["open", "close"])
        self.assertEqual(events[1]["reason"], "cap")

    def test_recovery_interrupted_restarts_60_s_count(self):
        two = {"a": (True, False), "b": (True, False)}
        three = dict(two, d=(True, False))
        steps = [(0, snap(3, READY3)), (1, snap(3, two)), (10, snap(3, three)),
                 (40, snap(3, two)), (50, snap(3, three)), (100, snap(3, three)), (110, snap(3, three))]
        events = run(Tracker(), steps)
        self.assertEqual(kinds(events), ["open", "failure_during_window", "close"])
        self.assertEqual((events[2]["t"], events[2]["reason"]), (110, "recovered"))

    def test_second_failure_during_window_keeps_original_window(self):
        two = {"a": (True, False), "b": (True, False)}
        steps = [(0, snap(3, READY3)), (1, snap(3, two)), (5, snap(3, {"a": (True, False)}))]
        events = run(Tracker(), steps)
        self.assertEqual(kinds(events), ["open", "failure_during_window"])

    def test_namespace_reset_drops_window_without_opening(self):
        two = {"a": (True, False), "b": (True, False)}
        steps = [(0, snap(3, READY3)), (1, snap(3, two)), (2, {}),
                 (3, snap(1, {"x": (False, False)}, uid="u2"))]
        self.assertEqual(kinds(run(Tracker(), steps)), ["open", "window_dropped"])


if __name__ == "__main__":
    unittest.main()
