"""Uji inferensi dan metrik melalui Compose atau port-forward kind."""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PROM = "http://127.0.0.1:9090"
BACKEND = "http://127.0.0.1:8000"
SERVICES = {"backend", "model-service"}
COUNTER = "ringkasbencana_http_requests_total"
HISTOGRAM = "ringkasbencana_http_request_duration_seconds"


def get_json(url, payload=None, timeout=10):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def query(prometheus_url, expr, labels=("service",)):
    response = get_json(f"{prometheus_url}/api/v1/query?{urlencode({'query': expr})}")
    if response["status"] != "success":
        raise RuntimeError(response)
    return {tuple(row["metric"][label] for label in labels): float(row["value"][1])
            for row in response["data"]["result"]}


def wait_for(check, description, seconds=35):
    deadline = time.monotonic() + seconds
    while True:
        if check():
            print(f"OK: {description}", flush=True)
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Gagal: {description}")
        time.sleep(2)


def check_metrics(prometheus_url, backend_url):
    def counters(status):
        return query(prometheus_url, f'{COUNTER}{{status="{status}"}}', ("service", "instance"))

    def services_with_increments(before, after):
        return {key[0] for key, value in after.items() if value > before.get(key, 0)}

    def targets_up():
        targets = get_json(f"{prometheus_url}/api/v1/targets")["data"]["activeTargets"]
        jobs = {name: [t for t in targets if t["labels"]["job"] == name]
                for name in SERVICES}
        for name in sorted(SERVICES):
            if not jobs[name]:
                print(f"{name}: target belum ditemukan", flush=True)
            for target in jobs[name]:
                if target["health"] != "up":
                    print(f"{name} {target['scrapeUrl']}: {target['lastError']}", flush=True)
        return all(group and all(t["health"] == "up" for t in group)
                   for group in jobs.values())

    wait_for(targets_up, "backend dan model-service UP")
    service_keys = {(service,) for service in SERVICES}
    wait_for(lambda: service_keys.issubset(query(prometheus_url, f"sum by (service) ({HISTOGRAM}_count)")),
             "baseline histogram tersedia")
    before = counters(200)
    before_error = counters(422)
    result = get_json(f"{backend_url}/summarize", {
        "text": "Banjir melanda wilayah setelah hujan deras. Petugas membantu evakuasi warga terdampak.",
        "mode": "sedang",
    }, timeout=75)
    if not result["ringkasan"].strip():
        raise RuntimeError("Backend mengembalikan ringkasan kosong")
    print(f"OK: inferensi {result['waktu_inferensi_ms']} ms")
    try:
        get_json(f"{backend_url}/summarize", {"text": "", "mode": "sedang"})
        raise RuntimeError("Request kosong seharusnya ditolak")
    except HTTPError as exc:
        if exc.code != 422:
            raise

    def requests_seen():
        return (SERVICES.issubset(services_with_increments(before, counters(200)))
                and "backend" in services_with_increments(before_error, counters(422)))
    wait_for(requests_seen, "request sukses dan HTTP 422 tercatat")
    for expr, name in [(f"sum by (service) ({HISTOGRAM}_count)", "histogram latency"),
                       (f"histogram_quantile(0.95, sum by (le,service) (rate({HISTOGRAM}_bucket[1m])))", "latency p95"),
                       (f"histogram_quantile(0.99, sum by (le,service) (rate({HISTOGRAM}_bucket[1m])))", "latency p99")]:
        def present():
            values = query(prometheus_url, expr)
            return all(math.isfinite(values.get(key, math.nan)) for key in service_keys)
        wait_for(present, name)
    for metric in ("process_cpu_seconds_total", "process_resident_memory_bytes"):
        values = query(prometheus_url, f'sum by (job) ({metric}{{job=~"backend|model-service"}})', ("job",))
        if not service_keys.issubset(values):
            raise RuntimeError(f"Metrik Linux belum lengkap: {metric}")
        by_job = {key[0]: value for key, value in values.items()}
        print(f"OK: {metric}: {by_job}")
    print("LULUS: Prometheus menerima metrik kedua API.")


@contextmanager
def port_forward(namespace, service, port, log_path):
    kubectl = os.getenv("KUBECTL", "kubectl")
    command = [kubectl, "-n", namespace, "port-forward", "--address", "127.0.0.1",
               f"svc/{service}", f":{port}"]
    with log_path.open("wb") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline and process.poll() is None:
                output = log_path.read_text(encoding="utf-8", errors="replace")
                match = re.search(r"Forwarding from 127\.0\.0\.1:(\d+) ->", output)
                if match:
                    yield f"http://127.0.0.1:{match[1]}"
                    return
                time.sleep(0.2)
            message = log_path.read_text(encoding="utf-8", errors="replace").strip()
            raise RuntimeError(f"Port-forward {service} gagal: {message or 'melewati 30 detik'}")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kubernetes", action="store_true", help="Buka port-forward sementara")
    parser.add_argument("--namespace", default="ringkasbencana")
    args = parser.parse_args()
    if not args.kubernetes:
        check_metrics(PROM, BACKEND)
        return

    with TemporaryDirectory(prefix="ringkas-monitoring-") as directory, ExitStack() as stack:
        urls = {}
        for service, port in (("prometheus", 9090), ("backend", 8000), ("grafana", 3000)):
            log_path = Path(directory) / f"{service}.log"
            urls[service] = stack.enter_context(port_forward(args.namespace, service, port, log_path))
        if get_json(f"{urls['grafana']}/api/health").get("database") != "ok":
            raise RuntimeError("Grafana belum siap")
        print("OK: Grafana siap", flush=True)
        check_metrics(urls["prometheus"], urls["backend"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        sys.exit(1)
