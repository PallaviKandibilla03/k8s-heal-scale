"""Read one run's raw records (data/raw/<run_id>/a<attempt>/) for analysis."""
import csv
import json
import os
from collections import defaultdict


def manifest(run_dir):
    with open(os.path.join(run_dir, "manifest.json")) as f:
        return json.load(f)


def series(run_dir, name, key):
    """{value of label `key`: [(t, value), ...] sorted by t} from prometheus/<name>.csv."""
    out = defaultdict(list)
    with open(os.path.join(run_dir, "prometheus", f"{name}.csv"), newline="") as f:
        for row in csv.DictReader(f):
            labels = json.loads(row["labels"])
            out[labels[key]].append((float(row["timestamp"]), float(row["value"])))
    return {k: sorted(v) for k, v in out.items()}


def replica_histories(run_dir):
    """HPA desired replicas r(t) per autoscaled Deployment."""
    raw = series(run_dir, "hpa_desired_replicas", "horizontalpodautoscaler")
    return {hpa: [(t, int(round(v))) for t, v in pts] for hpa, pts in raw.items()}
