"""
Log-file statistical analysis tool (spec item #11).

Reads the communication-state LOG FILES produced by gbn_node.py (not
any in-memory data) and derives, per run:
    - total PDUs the file was split into (first-time DATA/FIN sends)
    - total communication count (every logged send + receive event)
    - total timeout events
    - total retransmitted PDUs
    - total data errors / sequence errors detected at the receiver
    - total run time (from the log's start/finish timestamps)

It then groups runs by which parameter was swept (DataSize, SWSize,
ErrorRate, LostRate, Timeout) and produces comparison charts + a
results table, answering: "how does communication efficiency change
with data size, window size, PDU error rate, PDU loss rate and
timeout value?"
"""

import csv
import glob
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
LOG_DIR = os.path.join(PROJECT, "logs", "experiments")
RESULTS_CSV = os.path.join(HERE, "results.csv")
CHART_DIR = os.path.join(HERE, "charts")
REPORT_CSV = os.path.join(HERE, "log_derived_stats.csv")

SEND_RE = re.compile(r"^(\d+), pdu_to_send=(-?\d+), status=(\w+), ackedNo=(-?\d+), "
                      r"pduType=(\w+), outcome=(\w+)")
RECV_RE = re.compile(r"^(\d+), pdu_exp=(-?\d+), pdu_recv=(-?\d+), status=(\w+), pduType=(\w+)")
TIMEOUT_RE = re.compile(r"TIMEOUT event")
START_RE = re.compile(r"^# GBN communication log.*started (.+)$")
FINISHED_RE = re.compile(r"run finished in ([\d.]+)s")


def parse_log(path):
    """Parse one node's log file into a metrics dict, reading the raw text."""
    m = {
        "pdus_new_data": 0,       # first transmissions of DATA/FIN -> "PDUs the file was split into"
        "pdus_retransmitted": 0,  # status=TO sends of DATA/FIN
        "acks_sent": 0,
        "timeout_events": 0,
        "send_events": 0,
        "recv_events": 0,
        "recv_ok": 0,
        "recv_dataerr": 0,
        "recv_noerr_seqerr": 0,
        "lost_on_wire": 0,
        "corrupted_on_wire": 0,
        "run_time_s": None,
    }
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            if line.startswith("#"):
                if TIMEOUT_RE.search(line):
                    m["timeout_events"] += 1
                fm = FINISHED_RE.search(line)
                if fm:
                    m["run_time_s"] = float(fm.group(1))
                continue
            sm = SEND_RE.match(line)
            if sm:
                m["send_events"] += 1
                status, ptype, outcome = sm.group(3), sm.group(5), sm.group(6)
                if ptype in ("DATA", "FIN"):
                    if status == "New":
                        m["pdus_new_data"] += 1
                    elif status == "TO":
                        m["pdus_retransmitted"] += 1
                elif ptype in ("ACK", "FIN_ACK"):
                    m["acks_sent"] += 1
                if outcome == "LOST":
                    m["lost_on_wire"] += 1
                elif outcome == "CORRUPTED":
                    m["corrupted_on_wire"] += 1
                continue
            rm = RECV_RE.match(line)
            if rm:
                m["recv_events"] += 1
                status = rm.group(4)
                if status == "OK":
                    m["recv_ok"] += 1
                elif status == "DataErr":
                    m["recv_dataerr"] += 1
                elif status == "NoErr":
                    m["recv_noerr_seqerr"] += 1
                continue
    m["total_communication_count"] = m["send_events"] + m["recv_events"]
    return m


def discover_runs():
    """Find every (label -> [host1_log, host2_log]) pair under logs/experiments/."""
    runs = {}
    for path in sorted(glob.glob(os.path.join(LOG_DIR, "*_host*.log"))):
        base = os.path.basename(path)
        label = re.sub(r"_host[12]\.log$", "", base)
        runs.setdefault(label, []).append(path)
    return runs


def load_param_table():
    """Pull the swept parameter value + sweep name for each label from results.csv."""
    table = {}
    if os.path.isfile(RESULTS_CSV):
        with open(RESULTS_CSV, newline="") as f:
            for row in csv.DictReader(f):
                table[row["label"]] = row
    return table


def main():
    os.makedirs(CHART_DIR, exist_ok=True)
    runs = discover_runs()
    params = load_param_table()

    combined_rows = []
    for label, paths in runs.items():
        agg = {
            "pdus_new_data": 0, "pdus_retransmitted": 0, "acks_sent": 0,
            "timeout_events": 0, "send_events": 0, "recv_events": 0,
            "recv_ok": 0, "recv_dataerr": 0, "recv_noerr_seqerr": 0,
            "lost_on_wire": 0, "corrupted_on_wire": 0,
            "total_communication_count": 0,
        }
        run_time = None
        for p in paths:
            pm = parse_log(p)
            for k in agg:
                agg[k] += pm[k]
            if pm["run_time_s"] is not None:
                run_time = max(run_time or 0, pm["run_time_s"])

        row = {"label": label, "run_time_s": run_time, **agg}
        meta = params.get(label, {})
        row["sweep"] = meta.get("sweep", "baseline" if label == "baseline" else "")
        row["data_size"] = meta.get("data_size", "")
        row["error_rate"] = meta.get("error_rate", "")
        row["lost_rate"] = meta.get("lost_rate", "")
        row["sw_size"] = meta.get("sw_size", "")
        row["timeout_ms"] = meta.get("timeout_ms", "")
        row["csv_wall_time_s"] = meta.get("wall_time_s", "")
        combined_rows.append(row)

        if label == "baseline":
            # the single baseline run is a valid x=baseline data point on *every*
            # sweep's chart (SWSize=8, ErrorRate=2, ... all at once) -> replicate
            # it once per sweep so each chart shows its baseline point too.
            for sweep_name in ("DataSize", "SWSize", "ErrorRate", "LostRate", "Timeout"):
                dup = dict(row)
                dup["sweep"] = sweep_name
                combined_rows.append(dup)

    combined_rows.sort(key=lambda r: r["label"])
    fieldnames = ["label", "sweep", "data_size", "error_rate", "lost_rate", "sw_size", "timeout_ms",
                  "run_time_s", "csv_wall_time_s", "pdus_new_data", "pdus_retransmitted",
                  "acks_sent", "timeout_events", "send_events", "recv_events",
                  "total_communication_count", "recv_ok", "recv_dataerr",
                  "recv_noerr_seqerr", "lost_on_wire", "corrupted_on_wire"]
    with open(REPORT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in combined_rows:
            w.writerow(r)
    print(f"Parsed {len(combined_rows)} runs from raw log files -> {REPORT_CSV}")

    # cross-check log-derived run time against the harness's wall-clock time
    mismatches = 0
    for r in combined_rows:
        if r["run_time_s"] is not None and r["csv_wall_time_s"] not in ("", None):
            diff = abs(float(r["run_time_s"]) - float(r["csv_wall_time_s"]))
            if diff > 2.0:
                mismatches += 1
    print(f"Cross-check vs results.csv: {mismatches} runs differ by >2s (expected ~0)")

    _make_charts(combined_rows)


def _by_sweep(rows, sweep_name, x_field):
    pts = [(float(r[x_field]), r) for r in rows
           if r["sweep"] == sweep_name and r[x_field] not in ("", None)]
    pts.sort(key=lambda t: t[0])
    return pts


def _make_charts(rows):
    sweep_specs = [
        ("DataSize", "data_size", "Data field size per PDU (bytes)"),
        ("SWSize", "sw_size", "Sender sliding-window size (PDUs)"),
        ("ErrorRate", "error_rate", "PDU error rate (%)"),
        ("LostRate", "lost_rate", "PDU loss rate (%)"),
        ("Timeout", "timeout_ms", "Retransmission timeout (ms)"),
    ]

    # palette (brand-neutral, colorblind-safe)
    c_time = "#4C78A8"
    c_retrans = "#F58518"
    c_timeout = "#E45756"
    c_pdus = "#72B7B2"

    for sweep_name, x_field, x_label in sweep_specs:
        pts = _by_sweep(rows, sweep_name, x_field)
        if not pts:
            continue
        xs = [p[0] for p in pts]
        times = [p[1]["run_time_s"] for p in pts]
        retrans = [p[1]["pdus_retransmitted"] for p in pts]
        timeouts = [p[1]["timeout_events"] for p in pts]
        new_pdus = [p[1]["pdus_new_data"] for p in pts]

        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
        fig.suptitle(f"Effect of {sweep_name} on GBN transfer efficiency", fontsize=12, fontweight="bold")

        ax = axes[0]
        ax.plot(xs, times, marker="o", color=c_time, linewidth=2)
        ax.set_xlabel(x_label)
        ax.set_ylabel("Total transfer time (s)")
        ax.set_title("Transfer time")
        ax.grid(alpha=0.3)
        if sweep_name in ("DataSize",):
            ax.set_xscale("log", base=2)

        ax2 = axes[1]
        positions = list(range(len(xs)))
        ax2.bar([p - 0.19 for p in positions], retrans, width=0.38, label="Retransmitted PDUs", color=c_retrans)
        ax2.bar([p + 0.19 for p in positions], timeouts, width=0.38, label="Timeout events", color=c_timeout)
        ax2.set_xticks(positions)
        ax2.set_xticklabels([str(int(x)) if x == int(x) else str(x) for x in xs], rotation=0)
        ax2.set_xlabel(x_label)
        ax2.set_ylabel("Count")
        ax2.set_title("Retransmissions & timeouts")
        ax2.legend(fontsize=8)
        ax2.grid(alpha=0.3, axis="y")

        fig.tight_layout(rect=[0, 0, 1, 0.93])
        out = os.path.join(CHART_DIR, f"sweep_{sweep_name}.png")
        fig.savefig(out, dpi=150)
        plt.close(fig)
        print("wrote", out)

    # Summary overview chart: retransmission overhead ratio across all sweeps
    fig, ax = plt.subplots(figsize=(9, 5))
    labels, ratios, colors_list = [], [], []
    palette = {"DataSize": c_time, "SWSize": c_retrans, "ErrorRate": c_timeout,
               "LostRate": "#54A24B", "Timeout": "#B279A2"}
    for sweep_name, x_field, _x_label in sweep_specs:
        pts = _by_sweep(rows, sweep_name, x_field)
        for x, r in pts:
            total_sent = r["pdus_new_data"] + r["pdus_retransmitted"]
            ratio = (r["pdus_retransmitted"] / total_sent * 100) if total_sent else 0
            labels.append(f"{sweep_name}\n{x_field}={x:g}")
            ratios.append(ratio)
            colors_list.append(palette[sweep_name])
    ax.bar(range(len(labels)), ratios, color=colors_list)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=90, fontsize=6)
    ax.set_ylabel("Retransmitted PDUs / total PDUs sent (%)")
    ax.set_title("Retransmission overhead across all swept configurations")
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    out = os.path.join(CHART_DIR, "overview_retransmission_overhead.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
