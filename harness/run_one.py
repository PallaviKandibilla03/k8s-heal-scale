#!/usr/bin/env python3
"""Carry out one experiment run inside the cluster and upload its records to S3.

Sequence (Methodology 2.5): check the frozen configuration -> reset the boutique namespace
and apply the condition -> start k6 (warm-up, measured phase, cool-down) -> create the
faults at fixed offsets from the start of k6 -> export all records -> upload to S3 ->
upload the _COMPLETE marker last. Records of a failed attempt are still uploaded, with
error.json, so validity can be judged from the logs. Times are Unix seconds.
Python 3.9, standard library only; kubectl and k6 binaries are taken from TOOLS_DIR.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback

REPO = os.environ.get("REPO_DIR", "/repo")
TOOLS = os.environ.get("TOOLS_DIR", "/tools")
KUBECTL = os.path.join(TOOLS, "kubectl")
K6 = os.path.join(TOOLS, "k6")
PROM_URL = os.environ.get("PROM_URL", "http://mon-kube-prometheus-stack-prometheus.monitoring.svc:9090")
NS = "boutique"
AUTOSCALED = ["frontend", "productcatalogservice", "currencyservice"]
RESET_SECONDS = 300
WARMUP_SECONDS = 300
MEASURED_SECONDS = 1800

# Fault offsets in seconds from the start of k6: warm-up (300 s) + measured minute x 60
FAULT_SCHEDULES = {
    "standard": [(420, "pod-kill", "frontend"),
                 (1140, "container-kill", "productcatalogservice"),
                 (1860, "pod-kill", "currencyservice")],
    "tuning": [(480, "pod-kill", "frontend"),
               (1200, "container-kill", "productcatalogservice"),
               (1920, "pod-kill", "currencyservice")],
    "smoke": [(60, "pod-kill", "frontend")],
    "realism": [(240, "pod-kill", "frontend")],
}


def log(msg):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), msg, flush=True)


def kubectl(*args, input_text=None, check=True):
    result = subprocess.run([KUBECTL, *args], input=input_text, text=True, capture_output=True)
    if check and result.returncode != 0:
        raise RuntimeError(f"kubectl {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def read_condition(name):
    cond = {}
    with open(os.path.join(REPO, "config", "conditions", f"{name}.yaml")) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                key, value = line.split(":", 1)
                cond[key.strip()] = value.strip()
    return cond


def frozen_status(confirmatory):
    frozen = os.path.join(REPO, "config", "frozen.yaml")
    recorded = os.path.join(REPO, "config", "frozen.sha256")
    if not os.path.exists(frozen):
        if confirmatory:
            raise RuntimeError("confirmatory run requires config/frozen.yaml")
        return {"frozen": False}
    if not os.path.exists(recorded):
        if confirmatory:
            raise RuntimeError("confirmatory run requires config/frozen.sha256 (make freeze)")
        return {"frozen": False, "note": "frozen.yaml present but not yet frozen"}
    with open(frozen, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    with open(recorded) as f:
        expected = f.read().split()[0]
    if digest != expected:
        raise RuntimeError(f"frozen.yaml hash {digest} does not match frozen.sha256 {expected}")
    return {"frozen": True, "sha256": digest}


def reset(cond):
    start = time.time()
    kubectl("-n", "chaos-mesh", "delete", "podchaos", "--all")
    kubectl("delete", "namespace", NS, "--ignore-not-found", "--timeout=240s")
    kubectl("create", "namespace", NS)
    kubectl("apply", "-k", os.path.join(REPO, "deploy", "online-boutique"))
    if cond["hpa"] == "none":
        for d in AUTOSCALED:
            kubectl("-n", NS, "patch", "deployment", d, "-p", '{"spec":{"replicas":3}}')
    else:
        kubectl("apply", "-f", os.path.join(REPO, cond["hpa"]))
        if cond["remediation_aware"] == "yes":
            for d in AUTOSCALED:
                kubectl("-n", NS, "label", "hpa", d, "stabilisation=remediation-aware", "--overwrite")
    kubectl("-n", NS, "wait", "--for=condition=Available", "deployment", "--all", "--timeout=240s")
    kubectl("-n", NS, "wait", "--for=jsonpath={.status.readyReplicas}=3",
            *[f"deployment/{d}" for d in AUTOSCALED], "--timeout=240s")
    ready_after = time.time() - start
    if ready_after < RESET_SECONDS:
        time.sleep(RESET_SECONDS - ready_after)
    return start, ready_after


def hpa_snapshot(name):
    """The HPA's own view of a Deployment just before a fault: replicas and current metric value."""
    try:
        status = json.loads(kubectl("-n", NS, "get", "hpa", name, "-o", "json")).get("status", {})
    except (RuntimeError, ValueError):
        return None
    metrics = status.get("currentMetrics") or [{}]
    value = metrics[0].get("pods", {}).get("current", {}).get("averageValue")
    return {"current": status.get("currentReplicas"), "desired": status.get("desiredReplicas"), "metric": value}


def inject_faults(schedule, t0, run_id, out_dir, stop):
    path = os.path.join(out_dir, "faults.jsonl")
    for i, (offset, action, target) in enumerate(schedule, 1):
        delay = t0 + offset - time.time()
        if delay > 0 and stop.wait(delay):
            return
        with open(os.path.join(REPO, "faults", f"{action}.yaml")) as f:
            manifest = (f.read().replace("${FAULT_NAME}", f"{run_id}-f{i}")
                        .replace("${TARGET}", target).replace("${RUN_ID}", run_id))
        hpa_at_fault = hpa_snapshot(target)
        record = {"fault": i, "action": action, "target": target,
                  "scheduled": t0 + offset, "created": time.time(), "hpa_at_fault": hpa_at_fault}
        try:
            kubectl("apply", "-f", "-", input_text=manifest)
            record["ok"] = True
        except RuntimeError as exc:
            record["ok"] = False
            record["error"] = str(exc)
        log(f"fault {i} {action} {target} ok={record['ok']}")
        with open(path, "a") as f:
            f.write(json.dumps(record) + "\n")


def record_timeline(out_dir, stop, interval=2):
    """Every 2 s, record autoscaled pods (phase, Ready, deleting, restarts) and HPA replicas."""
    path = os.path.join(out_dir, "kubernetes", "timeline.jsonl")
    selector = "app in (" + ",".join(AUTOSCALED) + ")"
    while not stop.wait(interval):
        try:
            t = time.time()
            pods = json.loads(kubectl("-n", NS, "get", "pods", "-l", selector, "-o", "json"))["items"]
            hpas = json.loads(kubectl("-n", NS, "get", "hpa", "-o", "json"))["items"]
        except (RuntimeError, ValueError):
            continue
        record = {"t": t,
                  "pods": [{"name": q["metadata"]["name"], "app": q["metadata"]["labels"].get("app"),
                            "phase": q["status"].get("phase"),
                            "ready": any(c["type"] == "Ready" and c["status"] == "True"
                                         for c in q["status"].get("conditions", [])),
                            "deleting": "deletionTimestamp" in q["metadata"],
                            "restarts": sum(c.get("restartCount", 0)
                                            for c in q["status"].get("containerStatuses", []))}
                           for q in pods],
                  "hpa": {h["metadata"]["name"]: {"desired": h["status"].get("desiredReplicas"),
                                                  "current": h["status"].get("currentReplicas")}
                          for h in hpas}}
        with open(path, "a") as f:
            f.write(json.dumps(record) + "\n")


def save(out_dir, name, text):
    with open(os.path.join(out_dir, name), "w") as f:
        f.write(text)


def export_records(out_dir, run_id, start, end, since):
    subprocess.run([sys.executable, os.path.join(REPO, "harness", "export.py"), "--prom-url", PROM_URL,
                    "--start", str(int(start)), "--end", str(int(end)), "--out-dir", out_dir], check=True)
    k8s = os.path.join(out_dir, "kubernetes")
    os.makedirs(k8s, exist_ok=True)
    save(k8s, "events.json", kubectl("-n", NS, "get", "events", "-o", "json"))
    save(k8s, "hpa.json", kubectl("-n", NS, "get", "hpa", "-o", "json"))
    save(k8s, "pods.json", kubectl("-n", NS, "get", "pods", "-o", "json"))
    save(k8s, "deployments.json", kubectl("-n", NS, "get", "deployments", "-o", "json"))
    save(k8s, "podchaos.json", kubectl("-n", "chaos-mesh", "get", "podchaos", "-l", f"run-id={run_id}", "-o", "json"))
    since_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(since))
    result = subprocess.run([KUBECTL, "-n", "controller", "logs", "deploy/remediation-controller",
                             f"--since-time={since_iso}"], text=True, capture_output=True)
    save(k8s, "controller.log", result.stdout if result.returncode == 0 else f"unavailable: {result.stderr}")
    result = subprocess.run([KUBECTL, "-n", "controller", "get", "pods", "-l", "app=remediation-controller",
                             "-o", "json"], text=True, capture_output=True)
    save(k8s, "controller_pod.json", result.stdout if result.returncode == 0 else json.dumps({"unavailable": result.stderr}))


def upload(out_dir, bucket, prefix):
    subprocess.run(["aws", "s3", "cp", "--recursive", "--only-show-errors", out_dir,
                    f"s3://{bucket}/{prefix}/"], check=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run-id", required=True)
    p.add_argument("--attempt", type=int, default=1)
    p.add_argument("--block", required=True)
    p.add_argument("--seed", required=True)
    p.add_argument("--condition", required=True)
    p.add_argument("--profile", required=True)
    p.add_argument("--rate", required=True)
    p.add_argument("--fault-schedule", required=True, choices=sorted(FAULT_SCHEDULES))
    p.add_argument("--bucket", required=True)
    p.add_argument("--work-dir", default="/work")
    p.add_argument("--confirmatory", action="store_true")
    a = p.parse_args()

    if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,40}[a-z0-9])?", a.run_id):
        raise SystemExit("run id must be lowercase letters, digits and dashes")
    prefix = f"raw/{a.run_id}/a{a.attempt}"
    out_dir = os.path.join(a.work_dir, a.run_id, f"a{a.attempt}")
    os.makedirs(out_dir, exist_ok=True)
    cond = read_condition(a.condition)
    manifest = {"run_id": a.run_id, "attempt": a.attempt, "block": a.block, "seed": a.seed,
                "condition": a.condition, "condition_settings": cond, "profile": a.profile,
                "rate": float(a.rate), "fault_schedule": a.fault_schedule,
                "faults": FAULT_SCHEDULES[a.fault_schedule] if cond["faults"] == "yes" else [],
                "repo_commit": os.environ.get("REPO_COMMIT", "unknown"),
                "new_connection_per_iteration": os.environ.get("NEW_CONNECTION_PER_ITERATION", "false")}
    with open(os.path.join(REPO, "config", "versions.lock")) as f:
        save(out_dir, "versions.lock", f.read())
    error = None
    try:
        manifest["frozen_config"] = frozen_status(a.confirmatory)
        log(f"{a.run_id}: reset ({a.condition})")
        manifest["reset_start"], manifest["reset_ready_seconds"] = reset(cond)

        log(f"{a.run_id}: k6 {a.profile} at RATE={a.rate}")
        k6_dir = os.path.join(out_dir, "k6")
        os.makedirs(k6_dir, exist_ok=True)
        cmd = [K6, "run", "--no-color", "--tag", f"run_id={a.run_id}",
               "--out", f"csv={k6_dir}/requests.csv.gz", "-e", f"RATE={a.rate}",
               os.path.join(REPO, "load", f"{a.profile}.js")]
        stop = threading.Event()
        with open(os.path.join(k6_dir, "stdout.log"), "w") as k6_log:
            t0 = time.time()
            proc = subprocess.Popen(cmd, stdout=k6_log, stderr=subprocess.STDOUT)
            faults = threading.Thread(target=inject_faults, daemon=True,
                                      args=(manifest["faults"], t0, a.run_id, out_dir, stop))
            faults.start()
            os.makedirs(os.path.join(out_dir, "kubernetes"), exist_ok=True)
            timeline = threading.Thread(target=record_timeline, daemon=True, args=(out_dir, stop))
            timeline.start()
            manifest["k6_exit_code"] = proc.wait()
            t_end = time.time()
            stop.set()
            faults.join()
            timeline.join()
        manifest.update({"k6_start": t0, "measured_start": t0 + WARMUP_SECONDS,
                         "measured_end": t0 + WARMUP_SECONDS + MEASURED_SECONDS, "k6_end": t_end})

        log(f"{a.run_id}: export")
        time.sleep(30)
        export_records(out_dir, a.run_id, t0 - 60, t_end + 30, manifest["reset_start"])
    except Exception:
        error = traceback.format_exc()
        save(out_dir, "error.json", json.dumps({"error": error}, indent=2))
        log(f"{a.run_id}: failed\n{error}")
    finally:
        save(out_dir, "manifest.json", json.dumps(manifest, indent=2))
        upload(out_dir, a.bucket, prefix)
    if error:
        sys.exit(1)
    save(out_dir, "_COMPLETE", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "\n")
    subprocess.run(["aws", "s3", "cp", "--only-show-errors", os.path.join(out_dir, "_COMPLETE"),
                    f"s3://{a.bucket}/{prefix}/_COMPLETE"], check=True)
    log(f"{a.run_id}: complete")


if __name__ == "__main__":
    main()
