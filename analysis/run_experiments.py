"""
Parameter-sweep experiment harness (spec item #11: "从多个维度分析比较
不同的数据大小、窗口大小、PDU错误率、PDU丢失率和超时值时的通信效率").

Runs the GBN node pair in-process (two threads, one GBNNode each, just
like two real hosts talking over 127.0.0.1) for a matrix of
configurations, each one varying a single parameter away from a
baseline. For every run it:
  - writes a full per-run log file (so analyze_logs.py can independently
    re-derive the statistics straight from the log, as the spec asks),
  - verifies the transferred files are byte-identical to the originals,
  - records a summary row (elapsed time, PDU/timeout/retransmission
    counts, throughput) to results.csv.

A run that does not finish within PER_RUN_CAP_SECONDS is recorded as
"timed out" rather than hanging the whole sweep -- this is itself a
meaningful data point (some parameter combinations make Go-Back-N
effectively non-convergent).
"""

import csv
import hashlib
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import NodeConfig          # noqa: E402
from gbn_node import GBNNode           # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
TEST_FILE = os.path.join(PROJECT, "test_data", "testfile_150kb.bin")
LOG_DIR = os.path.join(PROJECT, "logs", "experiments")
RECV_DIR = os.path.join(PROJECT, "received", "experiments")
RESULTS_CSV = os.path.join(HERE, "results.csv")

BASE_PORT = 50000
PER_RUN_CAP_SECONDS = 25

BASELINE = dict(data_size=1024, error_rate=2.0, lost_rate=2.0, sw_size=8, timeout_ms=200)

SWEEPS = {
    "DataSize": ("data_size", [128, 256, 512, 1024, 2048, 4096]),
    "SWSize": ("sw_size", [1, 2, 4, 8, 16, 32, 64]),
    "ErrorRate": ("error_rate", [0, 2, 5, 10, 15, 20]),
    "LostRate": ("lost_rate", [0, 2, 5, 10, 15, 20]),
    "Timeout": ("timeout_ms", [50, 100, 200, 500, 1000, 2000]),
}


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_once(label, params, port_offset):
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(RECV_DIR, exist_ok=True)
    p1 = BASE_PORT + port_offset * 2
    p2 = p1 + 1

    recv1 = os.path.join(RECV_DIR, f"{label}_recv_by_host1.bin")
    recv2 = os.path.join(RECV_DIR, f"{label}_recv_by_host2.bin")
    log1 = os.path.join(LOG_DIR, f"{label}_host1.log")
    log2 = os.path.join(LOG_DIR, f"{label}_host2.log")

    cfg1 = NodeConfig(local_port=p1, peer_host="127.0.0.1", peer_port=p2,
                       data_size=params["data_size"], error_rate=params["error_rate"],
                       lost_rate=params["lost_rate"], sw_size=params["sw_size"],
                       init_seq_no=1, timeout_ms=params["timeout_ms"],
                       send_file=TEST_FILE, recv_file=recv1, log_file=log1, name=f"{label}-H1")
    cfg2 = NodeConfig(local_port=p2, peer_host="127.0.0.1", peer_port=p1,
                       data_size=params["data_size"], error_rate=params["error_rate"],
                       lost_rate=params["lost_rate"], sw_size=params["sw_size"],
                       init_seq_no=1, timeout_ms=params["timeout_ms"],
                       send_file=TEST_FILE, recv_file=recv2, log_file=log2, name=f"{label}-H2")

    node1 = GBNNode(cfg1, verbose=False)
    node2 = GBNNode(cfg2, verbose=False)

    result = {"label": label, **params}
    results_box = {}

    def _run(node, key):
        elapsed, stats = node.run(timeout_overall=PER_RUN_CAP_SECONDS)
        results_box[key] = (elapsed, stats)

    t1 = threading.Thread(target=_run, args=(node1, "h1"))
    t2 = threading.Thread(target=_run, args=(node2, "h2"))
    wall_start = time.monotonic()
    t1.start()
    t2.start()
    t1.join(timeout=PER_RUN_CAP_SECONDS + 2)
    t2.join(timeout=PER_RUN_CAP_SECONDS + 2)
    wall_elapsed = time.monotonic() - wall_start

    completed = ("h1" in results_box and "h2" in results_box
                 and node1.send_done.is_set() and node1.recv_done.is_set()
                 and node2.send_done.is_set() and node2.recv_done.is_set())

    integrity_ok = False
    if completed and os.path.isfile(recv1) and os.path.isfile(recv2):
        integrity_ok = (file_sha256(recv1) == file_sha256(TEST_FILE)
                         and file_sha256(recv2) == file_sha256(TEST_FILE))

    stats1 = node1.stats
    stats2 = node2.stats
    total_pdus_expected = -(-os.path.getsize(TEST_FILE) // params["data_size"])  # ceil div

    result.update({
        "completed": completed,
        "integrity_ok": integrity_ok,
        "wall_time_s": round(wall_elapsed, 3),
        "pdus_per_file": total_pdus_expected,
        "data_sent_h1": stats1["data_sent"],
        "data_sent_h2": stats2["data_sent"],
        "retransmits_h1": stats1["data_retrans_timeout"],
        "retransmits_h2": stats2["data_retrans_timeout"],
        "timeouts_h1": stats1["timeouts"],
        "timeouts_h2": stats2["timeouts"],
        "ack_sent_h1": stats1["ack_sent"],
        "ack_sent_h2": stats2["ack_sent"],
        "throughput_kBps": round((os.path.getsize(TEST_FILE) * 2 / 1024) / wall_elapsed, 2) if wall_elapsed > 0 else 0,
    })
    return result


def main():
    rows = []
    port_offset = 0

    # baseline itself
    rows.append(run_once("baseline", dict(BASELINE), port_offset)); port_offset += 1
    print("baseline:", rows[-1])

    for sweep_name, (field, values) in SWEEPS.items():
        for v in values:
            params = dict(BASELINE)
            params[field] = v
            if params == BASELINE:
                continue  # skip duplicate of baseline
            label = f"{sweep_name}={v}"
            print(f"running {label} ...", flush=True)
            row = run_once(label, params, port_offset)
            row["sweep"] = sweep_name
            rows.append(row)
            port_offset += 1
            print("  ->", {k: row[k] for k in ("completed", "integrity_ok", "wall_time_s",
                                                "retransmits_h1", "timeouts_h1")})

    # baseline gets a sweep tag too, for charting convenience (appears in every sweep at x=baseline value)
    for sweep_name, (field, _values) in SWEEPS.items():
        baseline_row = dict(rows[0])
        baseline_row["sweep"] = sweep_name
        baseline_row["label"] = f"{sweep_name}={BASELINE[field]}(baseline)"
        rows.append(baseline_row)

    fieldnames = sorted({k for r in rows for k in r.keys()})
    with open(RESULTS_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"\nWrote {len(rows)} rows to {RESULTS_CSV}")


if __name__ == "__main__":
    main()
