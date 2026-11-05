"""Export one run's telemetry from Prometheus to CSV files.

Each query is fetched with query_range at a 15 s step over the run window and written to
<out_dir>/prometheus/<name>.csv in long format (timestamp, labels as JSON, value).
queries.json records every query, the step and the window. Raw files are written once and
never edited; all derived values are computed by the analysis scripts.

Usage: python3 harness/export.py --prom-url URL --start UNIX --end UNIX --out-dir DIR
"""
import argparse
import csv
import json
import os
import urllib.parse
import urllib.request

STEP = "15s"
NS = 'namespace="boutique"'
CPU = f'container_cpu_usage_seconds_total{{{NS},container!="",container!="POD"}}'
REQ = f'kube_pod_container_resource_requests{{{NS},resource="cpu"}}'

# cpu_util_all and cpu_util_ready use the same expressions as the Prometheus Adapter rules
# in deploy/prometheus-adapter/values.yaml, restricted to the boutique namespace.
UTIL_ALL = f"sum by (pod) (rate({CPU}[1m])) / sum by (pod) ({REQ})"
UTIL_READY = (f"({UTIL_ALL}) and on (pod) (kube_pod_status_ready{{{NS},condition=\"true\"}} == 1) "
              f"unless on (pod) kube_pod_deletion_timestamp{{{NS}}}")

QUERIES = {
    "hpa_desired_replicas": f"kube_horizontalpodautoscaler_status_desired_replicas{{{NS}}}",
    "hpa_current_replicas": f"kube_horizontalpodautoscaler_status_current_replicas{{{NS}}}",
    "deployment_spec_replicas": f"kube_deployment_spec_replicas{{{NS}}}",
    "deployment_ready_replicas": f"kube_deployment_status_replicas_ready{{{NS}}}",
    "pod_ready": f'kube_pod_status_ready{{{NS},condition="true"}}',
    "pod_phase": f"kube_pod_status_phase{{{NS}}} == 1",
    "pod_created": f"kube_pod_created{{{NS}}}",
    "pod_deletion_timestamp": f"kube_pod_deletion_timestamp{{{NS}}}",
    "container_restarts": f"kube_pod_container_status_restarts_total{{{NS}}}",
    "pod_cpu_request": REQ,
    "container_cpu_seconds": CPU,
    "cpu_util_all": UTIL_ALL,
    "cpu_util_ready": UTIL_READY,
}


def query_range(prom_url, query, start, end):
    params = urllib.parse.urlencode({"query": query, "start": start, "end": end, "step": STEP})
    with urllib.request.urlopen(f"{prom_url}/api/v1/query_range?{params}", timeout=120) as resp:
        body = json.load(resp)
    if body.get("status") != "success":
        raise RuntimeError(f"query failed: {query}: {body}")
    return body["data"]["result"]


def write_csv(path, result):
    rows = 0
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "labels", "value"])
        for series in result:
            labels = json.dumps(series["metric"], sort_keys=True)
            for ts, value in series["values"]:
                writer.writerow([ts, labels, value])
                rows += 1
    return len(result), rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prom-url", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    prom_dir = os.path.join(args.out_dir, "prometheus")
    os.makedirs(prom_dir, exist_ok=True)
    with open(os.path.join(prom_dir, "queries.json"), "w") as f:
        json.dump({"step": STEP, "start": args.start, "end": args.end, "queries": QUERIES}, f, indent=2)

    for name, query in QUERIES.items():
        result = query_range(args.prom_url, query, args.start, args.end)
        n_series, n_rows = write_csv(os.path.join(prom_dir, f"{name}.csv"), result)
        print(f"{name:28s} {n_series:4d} series {n_rows:7d} rows")


if __name__ == "__main__":
    main()
