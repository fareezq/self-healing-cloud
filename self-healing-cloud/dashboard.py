"""
Dashboard & Report Generator
=============================
Reads healing_log.txt and produces:
  1. A human-readable summary printed to the terminal.
  2. An HTML report saved to reports/report.html.

Log format produced by self_healer.py:
    2024-01-15 10:30:01 | INFO     | [START]   Traffic Monitor | PID=1234 | ...
    2024-01-15 10:30:11 | INFO     | [CHECK]   Traffic Monitor | STATUS=RUNNING | PID=1234
    2024-01-15 10:30:21 | WARNING  | [DOWN]    Water Supply Monitor | STATUS=CRASHED | PID=1235 | ExitCode=1
    2024-01-15 10:30:22 | INFO     | [RESTART] Water Supply Monitor | STATUS=RESTARTED | NewPID=1240 | RestartCount=1
    2024-01-15 10:30:22 | INFO     | [CYCLE]   #1 complete | Next check in 10s

This script parses those tags ([START], [DOWN], [RESTART], [CYCLE]) to build
statistics per service without any external dependencies.

Author : Smart City Project — BCA Final Year
"""

import os
import re
import sys
import json
from datetime import datetime
from collections import defaultdict

# Ensure Unicode displays correctly in Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ══════════════════════════════════════════════════════════════
# Paths
# ══════════════════════════════════════════════════════════════
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

# Read report/log paths from config if available, else use defaults
def _load_paths():
    """Load log_file and report_file paths from config.json."""
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        log    = os.path.join(BASE_DIR, cfg.get("log_file",    "logs/healing_log.txt"))
        report = os.path.join(BASE_DIR, cfg.get("report_file", "reports/report.html"))
        return log, report, cfg.get("services", [])
    return (
        os.path.join(BASE_DIR, "logs/healing_log.txt"),
        os.path.join(BASE_DIR, "reports/report.html"),
        []
    )

LOG_FILE, REPORT_FILE, SERVICES_CFG = _load_paths()


# ──────────────────────────────────────────────────────────────
# STEP 1 — Parse the healing log
# ──────────────────────────────────────────────────────────────

# Regex to match a log line:  timestamp | LEVEL | message
LOG_LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"   # timestamp
    r" \| (?P<level>\w+)\s*"                             # log level
    r" \| (?P<msg>.+)$"                                  # message
)

# Tags we care about in the message field
TAG_RE = re.compile(r"^\[(?P<tag>[A-Z]+)\]\s+(?P<rest>.+)$")


def parse_log(log_path: str) -> dict:
    """
    Read healing_log.txt line by line and extract per-service statistics.

    Returns a dict keyed by service name:
      {
        "starts":         int,   # how many times this service was started
        "crashes":        int,   # how many DOWN events
        "restarts":       int,   # how many RESTART events
        "first_seen":     datetime or None,
        "last_restart":   datetime or None,
        "total_cycles":   int,   # [CYCLE] entries  (shared across all services)
        "start_times":    list[datetime],
        "crash_times":    list[datetime],
      }
    """
    if not os.path.exists(log_path):
        print(f"[WARNING] Log file not found: {log_path}")
        print("          Run self_healer.py first to generate data.")
        return {}

    # Default structure for a service we haven't seen before
    def new_service_record():
        return {
            "starts":       0,
            "crashes":      0,
            "restarts":     0,
            "first_seen":   None,
            "last_restart": None,
            "start_times":  [],
            "crash_times":  [],
        }

    stats        = defaultdict(new_service_record)
    total_cycles = 0

    with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue

            m = LOG_LINE_RE.match(line)
            if not m:
                continue   # skip lines that don't match our format

            ts_str = m.group("ts")
            msg    = m.group("msg")

            # Parse the timestamp
            try:
                ts = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                continue

            # Look for a [TAG] at the start of the message
            tag_m = TAG_RE.match(msg)
            if not tag_m:
                continue

            tag  = tag_m.group("tag")
            rest = tag_m.group("rest")

            # ── Extract the service name (first token before ' | ') ──
            # Example rest: "Traffic Monitor | STATUS=RUNNING | PID=1234"
            service_name = rest.split(" | ")[0].strip()

            if tag == "CYCLE":
                # [CYCLE] lines are not service-specific
                total_cycles += 1
                continue

            rec = stats[service_name]

            if rec["first_seen"] is None:
                rec["first_seen"] = ts

            if tag == "START":
                rec["starts"] += 1
                rec["start_times"].append(ts)

            elif tag == "DOWN":
                rec["crashes"] += 1
                rec["crash_times"].append(ts)

            elif tag == "RESTART":
                rec["restarts"]     += 1
                rec["last_restart"] = ts

    # Attach total_cycles to every record (useful for the report)
    for rec in stats.values():
        rec["total_cycles"] = total_cycles

    return dict(stats)


# ──────────────────────────────────────────────────────────────
# STEP 2 — Compute derived metrics
# ──────────────────────────────────────────────────────────────

def compute_metrics(stats: dict) -> dict:
    """
    Add derived values (uptime %, mean time between crashes) to each record.

    uptime_pct = ((total_cycles - crashes) / total_cycles) * 100
    We assume each [DOWN] event = one missed check cycle.
    """
    enriched = {}
    for name, rec in stats.items():
        cycles = rec.get("total_cycles", 1) or 1   # avoid /0

        # How many cycles was the service DOWN? = number of DOWN events
        down_cycles   = rec["crashes"]
        uptime_pct    = max(0.0, (cycles - down_cycles) / cycles * 100)

        # Mean time between failures (MTBF)
        if len(rec["crash_times"]) > 1:
            gaps    = [
                (rec["crash_times"][i+1] - rec["crash_times"][i]).total_seconds()
                for i in range(len(rec["crash_times"]) - 1)
            ]
            mtbf_s  = sum(gaps) / len(gaps)
        elif rec["first_seen"] and rec["crash_times"]:
            mtbf_s  = (rec["crash_times"][0] - rec["first_seen"]).total_seconds()
        else:
            mtbf_s  = None   # no crashes = no MTBF to report (good!)

        enriched[name] = {**rec,
                          "uptime_pct": round(uptime_pct, 2),
                          "mtbf_s":     round(mtbf_s, 1) if mtbf_s else None}
    return enriched


# ──────────────────────────────────────────────────────────────
# STEP 3 — Terminal summary
# ──────────────────────────────────────────────────────────────

def print_summary(metrics: dict):
    """Print a formatted summary table to the terminal."""
    if not metrics:
        print("\n  [No data] No log entries found. Run self_healer.py first.")
        return

    width = 80
    print("\n" + "=" * width)
    print(f"{'  SMART CITY SELF-HEALER — ANALYSIS REPORT':^{width}}")
    print(f"{'  Generated: ' + datetime.now().strftime('%Y-%m-%d %H:%M:%S'):^{width}}")
    print("=" * width)

    print(f"\n  {'Service':<28} {'Starts':>6} {'Crashes':>8} "
          f"{'Restarts':>9} {'Uptime %':>9} {'MTBF (s)':>10}")
    print(f"  {'-' * 74}")

    for name, m in metrics.items():
        mtbf = f"{m['mtbf_s']:.1f}" if m["mtbf_s"] else "N/A"
        print(
            f"  {name:<28} {m['starts']:>6} {m['crashes']:>8} "
            f"{m['restarts']:>9} {m['uptime_pct']:>8.2f}% {mtbf:>10}"
        )

    total_cycles = next(iter(metrics.values())).get("total_cycles", 0)
    print(f"\n  Total monitoring cycles logged : {total_cycles}")
    print("=" * width + "\n")


# ──────────────────────────────────────────────────────────────
# STEP 4 — HTML Report Generator
# ──────────────────────────────────────────────────────────────

def generate_html_report(metrics: dict, output_path: str):
    """
    Write a styled HTML report to output_path.

    The report uses embedded CSS (no external dependencies) so it works
    offline and can be opened directly in any browser.
    """
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_cycles = next(iter(metrics.values())).get("total_cycles", 0) if metrics else 0

    # ── Build table rows ──────────────────────────────────────────
    rows_html = ""
    for name, m in metrics.items():
        # Colour-code uptime cell
        if m["uptime_pct"] >= 99:
            uptime_cls = "status-ok"
        elif m["uptime_pct"] >= 90:
            uptime_cls = "status-warn"
        else:
            uptime_cls = "status-down"

        mtbf      = f"{m['mtbf_s']:.1f} s" if m["mtbf_s"] else "No crashes"
        first_seen = m["first_seen"].strftime("%Y-%m-%d %H:%M:%S") if m["first_seen"] else "—"

        rows_html += f"""
        <tr>
            <td><strong>{name}</strong></td>
            <td>{m['starts']}</td>
            <td class="{'status-down' if m['crashes'] > 0 else 'status-ok'}">{m['crashes']}</td>
            <td>{m['restarts']}</td>
            <td class="{uptime_cls}">{m['uptime_pct']:.2f}%</td>
            <td>{mtbf}</td>
            <td>{first_seen}</td>
        </tr>"""

    # ── Full HTML page ─────────────────────────────────────────────
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Smart City Self-Healer — Report</title>
    <style>
        /* ── Reset & Base ── */
        *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: 'Segoe UI', Arial, sans-serif;
            background: #0d1117;
            color: #c9d1d9;
            min-height: 100vh;
            padding: 30px 20px;
        }}

        /* ── Layout ── */
        .container {{ max-width: 1100px; margin: 0 auto; }}

        /* ── Header ── */
        .header {{
            text-align: center;
            margin-bottom: 36px;
        }}
        .header h1 {{
            font-size: 2rem;
            color: #58a6ff;
            letter-spacing: 1px;
        }}
        .header p {{
            color: #8b949e;
            margin-top: 8px;
            font-size: 0.95rem;
        }}

        /* ── Summary Cards ── */
        .cards {{
            display: flex;
            gap: 16px;
            flex-wrap: wrap;
            margin-bottom: 32px;
            justify-content: center;
        }}
        .card {{
            background: #161b22;
            border: 1px solid #30363d;
            border-radius: 10px;
            padding: 20px 30px;
            text-align: center;
            min-width: 160px;
            flex: 1;
        }}
        .card .value {{
            font-size: 2.2rem;
            font-weight: 700;
            color: #58a6ff;
        }}
        .card .label {{
            font-size: 0.8rem;
            color: #8b949e;
            margin-top: 4px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        /* ── Table ── */
        .table-wrap {{
            background: #161b22;
            border: 1px solid #30363d;
            border-radius: 10px;
            overflow: hidden;
            margin-bottom: 32px;
        }}
        .table-title {{
            padding: 16px 24px;
            font-size: 1rem;
            font-weight: 600;
            color: #58a6ff;
            border-bottom: 1px solid #30363d;
            background: #1c2128;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.9rem;
        }}
        thead th {{
            background: #1c2128;
            padding: 12px 16px;
            text-align: left;
            color: #8b949e;
            font-weight: 600;
            font-size: 0.8rem;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        tbody tr {{ border-top: 1px solid #21262d; }}
        tbody tr:hover {{ background: #1c2128; }}
        tbody td {{ padding: 14px 16px; }}

        /* ── Status Colours ── */
        .status-ok   {{ color: #3fb950; font-weight: 600; }}
        .status-warn {{ color: #d29922; font-weight: 600; }}
        .status-down {{ color: #f85149; font-weight: 600; }}

        /* ── Architecture Section ── */
        .section {{
            background: #161b22;
            border: 1px solid #30363d;
            border-radius: 10px;
            padding: 24px;
            margin-bottom: 24px;
        }}
        .section h2 {{
            font-size: 1.1rem;
            color: #58a6ff;
            margin-bottom: 14px;
        }}
        .section p, .section li {{
            color: #8b949e;
            line-height: 1.7;
            font-size: 0.92rem;
        }}
        .section ul {{ padding-left: 20px; }}
        .section li {{ margin-bottom: 6px; }}
        code {{
            background: #0d1117;
            color: #79c0ff;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: 'Consolas', monospace;
        }}

        /* ── Footer ── */
        footer {{
            text-align: center;
            color: #8b949e;
            font-size: 0.8rem;
            margin-top: 20px;
        }}
    </style>
</head>
<body>
<div class="container">

    <!-- Header -->
    <div class="header">
        <h1>AI-Driven Self-Healing Cloud</h1>
        <p>Smart City Infrastructure Monitoring Report &nbsp;|&nbsp; Generated: {generated_at}</p>
    </div>

    <!-- Summary Cards -->
    <div class="cards">
        <div class="card">
            <div class="value">{len(metrics)}</div>
            <div class="label">Services Monitored</div>
        </div>
        <div class="card">
            <div class="value">{total_cycles}</div>
            <div class="label">Health Check Cycles</div>
        </div>
        <div class="card">
            <div class="value">{sum(m['crashes'] for m in metrics.values())}</div>
            <div class="label">Total Crashes Detected</div>
        </div>
        <div class="card">
            <div class="value">{sum(m['restarts'] for m in metrics.values())}</div>
            <div class="label">Auto-Restarts Performed</div>
        </div>
        <div class="card">
            <div class="value">
                {f"{sum(m['uptime_pct'] for m in metrics.values()) / len(metrics):.1f}%" if metrics else "N/A"}
            </div>
            <div class="label">Avg Service Uptime</div>
        </div>
    </div>

    <!-- Main Table -->
    <div class="table-wrap">
        <div class="table-title">Per-Service Statistics</div>
        <table>
            <thead>
                <tr>
                    <th>Service Name</th>
                    <th>Starts</th>
                    <th>Crashes</th>
                    <th>Restarts</th>
                    <th>Uptime %</th>
                    <th>MTBF</th>
                    <th>First Seen</th>
                </tr>
            </thead>
            <tbody>
                {rows_html if rows_html else '<tr><td colspan="7" style="text-align:center;color:#8b949e;padding:30px;">No data — run self_healer.py first.</td></tr>'}
            </tbody>
        </table>
    </div>

    <!-- Architecture Section -->
    <div class="section">
        <h2>How the Self-Healing System Works</h2>
        <ul>
            <li><strong>Health Check Loop:</strong> <code>self_healer.py</code> runs every
                <code>check_interval_seconds</code> (set in <code>config.json</code>).  On each
                cycle it calls <code>process.poll()</code> on every child process.</li>
            <li><strong>Failure Detection:</strong> <code>poll()</code> returns <code>None</code>
                while a process is alive. Any other return value means the process has exited —
                whether cleanly or due to a crash.</li>
            <li><strong>Auto-Restart:</strong> On detecting a DOWN service, the healer calls
                <code>subprocess.Popen()</code> with the same script path, records the new PID,
                increments the restart counter, and logs the event.</li>
            <li><strong>Real-World Parallel:</strong> This mirrors Kubernetes ReplicaSets — if a
                Pod's container exits, the controller restarts it automatically, keeping the
                declared number of healthy replicas.</li>
        </ul>
    </div>

    <!-- Glossary -->
    <div class="section">
        <h2>Metric Definitions</h2>
        <ul>
            <li><strong>Starts</strong> — total times the service process was launched (initial + restarts).</li>
            <li><strong>Crashes</strong> — number of <code>[DOWN]</code> events recorded (process exited unexpectedly).</li>
            <li><strong>Restarts</strong> — number of times the healer successfully relaunched the service.</li>
            <li><strong>Uptime %</strong> — <code>(check_cycles − crash_cycles) / check_cycles × 100</code>.</li>
            <li><strong>MTBF</strong> — Mean Time Between Failures; average gap between consecutive crash events.</li>
        </ul>
    </div>

    <footer>
        BCA Final Year Project &nbsp;|&nbsp; AI-Driven Self-Healing Cloud for Smart City
        &nbsp;|&nbsp; {generated_at}
    </footer>

</div>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write(html)

    print(f"  [OK] HTML report saved -> {output_path}")


# ──────────────────────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────────────────────

def main():
    """
    Main function — orchestrates log parsing, metric computation,
    terminal summary, and HTML report generation.
    """
    print("\n  Smart City Self-Healer — Dashboard & Report Generator")
    print(f"  Reading log : {LOG_FILE}")
    print()

    # 1. Parse raw log
    raw_stats = parse_log(LOG_FILE)
    if not raw_stats:
        print("  No data to report. Start self_healer.py and let it run for a while.")
        sys.exit(0)

    # 2. Enrich with derived metrics
    metrics = compute_metrics(raw_stats)

    # 3. Print terminal summary
    print_summary(metrics)

    # 4. Generate HTML report
    generate_html_report(metrics, REPORT_FILE)
    print(f"\n  Open '{REPORT_FILE}' in your browser to view the full report.\n")


if __name__ == "__main__":
    main()
