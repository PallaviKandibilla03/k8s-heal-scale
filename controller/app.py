"""Remediation-aware scaling stabilisation controller (M2, conditions C2 and C3).

Every POLL_SECONDS the controller reads the pods of the autoscaled Deployments and their desired
replica counts in NAMESPACE (Methodology 3.4, clarified in docs/DEVIATIONS.md #2):
  - A pod that was Ready and not terminating at the previous poll is lost if it is now NotReady,
    has a deletion timestamp, or has disappeared.
  - NotReady without deletion is a failure. A deleted or vanished pod is compared with the
    decrease in the Deployment's desired replicas over the preceding LOOKBACK_SECONDS: no
    decrease is a failure; a decrease covering all deleted pods is an intentional scale-down;
    a smaller decrease is ambiguous. Scale-downs and ambiguous losses are logged and never open
    a window. Pods that were never Ready (e.g. created by a scale-up) never open a window.
  - A failure opens a remediation window: the HPA's spec.behavior.scaleUp.
    stabilizationWindowSeconds is set to H_SECONDS.
  - The window closes when the Deployment has at least its pre-failure number of Ready pods
    continuously for CLOSE_READY_SECONDS, or CAP_SECONDS after it opened; the original value is
    then restored (the field is removed if it was not set).
Only HPAs labelled stabilisation=remediation-aware are patched. Replica counts are never
changed. Every decision, patch and restore is logged as one JSON line.
"""
import json
import os
import sys
import time
from collections import deque

AUTOSCALED = ("frontend", "productcatalogservice", "currencyservice")
LABEL = "stabilisation=remediation-aware"


class Tracker:
    """Decision logic only; takes snapshots and returns events, with no Kubernetes access.

    snapshot: {deployment: {"desired": int, "uid": str, "pods": {name: (ready, deleting)}}}
    """

    def __init__(self, lookback=30, close_ready=60, cap=300):
        self.lookback, self.close_ready, self.cap = lookback, close_ready, cap
        self.prev, self.uid, self.desired, self.windows = {}, {}, {}, {}

    def _forget(self, dep, events, reason):
        if dep in self.windows:
            events.append({"event": "window_dropped", "deployment": dep, "reason": reason})
        for store in (self.prev, self.uid, self.desired, self.windows):
            store.pop(dep, None)

    def step(self, t, snapshot):
        events = []
        for dep in list(self.prev):
            if dep not in snapshot:
                self._forget(dep, events, "deployment removed")
        for dep, state in snapshot.items():
            if dep in self.uid and self.uid[dep] != state["uid"]:
                self._forget(dep, events, "deployment recreated")
            pods, desired = state["pods"], state["desired"]
            history = self.desired.setdefault(dep, deque())
            prev = self.prev.get(dep)
            if prev is not None:
                ok_before = [n for n, (ready, deleting) in prev.items() if ready and not deleting]
                not_ready, removed = [], []
                for n in ok_before:
                    if n not in pods or pods[n][1]:
                        removed.append(n)
                    elif not pods[n][0]:
                        not_ready.append(n)
                recent = [d for ts, d in history if t - self.lookback <= ts < t]
                decrease = max(0, max(recent, default=desired) - desired)
                failed = list(not_ready)
                if removed:
                    if decrease == 0:
                        failed += removed
                    elif decrease >= len(removed):
                        events.append({"event": "scale_down", "deployment": dep, "pods": removed,
                                       "desired_decrease": decrease})
                    else:
                        events.append({"event": "ambiguous", "deployment": dep, "pods": removed,
                                       "desired_decrease": decrease})
                if failed:
                    if dep in self.windows:
                        events.append({"event": "failure_during_window", "deployment": dep, "pods": failed})
                    else:
                        self.windows[dep] = {"opened": t, "pre_ready": len(ok_before), "ready_since": None}
                        events.append({"event": "open", "deployment": dep, "pods": failed,
                                       "pre_ready": len(ok_before)})
            window = self.windows.get(dep)
            if window:
                ready_now = sum(1 for ready, deleting in pods.values() if ready and not deleting)
                reason = None
                if t - window["opened"] >= self.cap:
                    reason = "cap"
                elif ready_now >= window["pre_ready"]:
                    if window["ready_since"] is None:
                        window["ready_since"] = t
                    elif t - window["ready_since"] >= self.close_ready:
                        reason = "recovered"
                else:
                    window["ready_since"] = None
                if reason:
                    events.append({"event": "close", "deployment": dep, "reason": reason,
                                   "open_seconds": round(t - window["opened"], 1)})
                    del self.windows[dep]
            history.append((t, desired))
            while history and history[0][0] < t - self.lookback:
                history.popleft()
            self.prev[dep], self.uid[dep] = dict(pods), state["uid"]
        return events


def log(record):
    record.setdefault("t", time.time())
    print(json.dumps(record), flush=True)


def main():
    from kubernetes import client, config

    config.load_incluster_config()
    core, apps, hpa_api = client.CoreV1Api(), client.AppsV1Api(), client.AutoscalingV2Api()
    ns = os.environ.get("NAMESPACE", "boutique")
    h = int(os.environ["H_SECONDS"])
    poll = float(os.environ.get("POLL_SECONDS", "1"))
    tracker = Tracker(int(os.environ.get("LOOKBACK_SECONDS", "30")),
                      int(os.environ.get("CLOSE_READY_SECONDS", "60")),
                      int(os.environ.get("CAP_SECONDS", "300")))
    selector = "app in (" + ",".join(AUTOSCALED) + ")"
    originals = {}

    def set_window(dep, value):
        hpa_api.patch_namespaced_horizontal_pod_autoscaler(
            dep, ns, {"spec": {"behavior": {"scaleUp": {"stabilizationWindowSeconds": value}}}},
            _content_type="application/merge-patch+json")

    log({"event": "start", "h_seconds": h, "poll_seconds": poll, "namespace": ns,
         "lookback_seconds": tracker.lookback, "close_ready_seconds": tracker.close_ready,
         "cap_seconds": tracker.cap})
    while True:
        t = time.time()
        try:
            deps = {d.metadata.name: d for d in apps.list_namespaced_deployment(ns).items
                    if d.metadata.name in AUTOSCALED}
            snapshot = {name: {"desired": d.spec.replicas or 0, "uid": d.metadata.uid, "pods": {}}
                        for name, d in deps.items()}
            for p in core.list_namespaced_pod(ns, label_selector=selector).items:
                app = (p.metadata.labels or {}).get("app")
                if app in snapshot:
                    ready = any(c.type == "Ready" and c.status == "True" for c in (p.status.conditions or []))
                    snapshot[app]["pods"][p.metadata.name] = (ready, p.metadata.deletion_timestamp is not None)
            marked = {x.metadata.name for x in
                      hpa_api.list_namespaced_horizontal_pod_autoscaler(ns, label_selector=LABEL).items}
        except client.ApiException as exc:
            log({"event": "read_error", "status": exc.status})
            time.sleep(poll)
            continue
        for event in tracker.step(t, snapshot):
            dep = event["deployment"]
            if dep not in marked and dep not in originals:
                continue
            event["t"] = t
            log(event)
            try:
                if event["event"] == "open":
                    current = hpa_api.read_namespaced_horizontal_pod_autoscaler(dep, ns)
                    behavior = current.spec.behavior
                    originals[dep] = (behavior.scale_up.stabilization_window_seconds
                                      if behavior and behavior.scale_up else None)
                    set_window(dep, h)
                    log({"event": "patch", "deployment": dep, "value": h, "original": originals[dep]})
                elif event["event"] == "close":
                    original = originals.pop(dep, None)
                    set_window(dep, original)
                    log({"event": "restore", "deployment": dep, "value": original})
                elif event["event"] == "window_dropped":
                    originals.pop(dep, None)
            except client.ApiException as exc:
                log({"event": "patch_error", "deployment": dep, "status": exc.status})
        time.sleep(max(0.0, poll - (time.time() - t)))


if __name__ == "__main__":
    sys.exit(main())
