# AI-Driven Self-Healing Cloud for Smart City

> BCA Final Year Project — PRJN26-054
>
> A Python-based infrastructure health monitoring system that automatically
> detects and recovers from service failures — demonstrating the core concept
> behind cloud-native self-healing (Kubernetes, AWS Auto Scaling, Azure VMSS).

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Smart City Context](#2-smart-city-context)
3. [Architecture](#3-architecture)
4. [Project Structure](#4-project-structure)
5. [How to Set Up](#5-how-to-set-up)
6. [How to Run](#6-how-to-run)
7. [How to Demo the Self-Healing](#7-how-to-demo-the-self-healing)
8. [Configuration Reference](#8-configuration-reference)
9. [Understanding the Code — Viva Guide](#9-understanding-the-code--viva-guide)
10. [Real-World Comparison (Kubernetes)](#10-real-world-comparison-kubernetes)
11. [Screenshots Guide](#11-screenshots-guide)
12. [Troubleshooting](#12-troubleshooting)

---

## 1. Project Overview

This project simulates a **Smart City cloud infrastructure** where three critical
services run continuously:

| Service | What it simulates |
|---|---|
| Traffic Monitor | Reads traffic flow and congestion data from city intersections |
| Water Supply Monitor | Tracks water pressure, flow rate, and reservoir levels |
| Power Grid Monitor | Monitors substation loads, voltage, frequency, and renewable energy |

The **Self-Healing Monitor (`self_healer.py`)** is the engine that:

- Starts all three services as child processes.
- Checks every 10 seconds whether each process is still running.
- If a process has crashed or stopped → **automatically restarts it**.
- Logs every health check, failure, and restart to `logs/healing_log.txt`.
- Displays a live terminal dashboard showing current status of all services.

The **Dashboard (`dashboard.py`)** reads that log and generates:

- A terminal statistics table (uptime %, crash count, MTBF).
- A dark-themed HTML report (`reports/report.html`) you can open in any browser.

---

## 2. Smart City Context

A Smart City relies on hundreds of microservices running 24/7:
traffic signals, water SCADA, power grids, emergency dispatch, public transport
routing, air quality sensors, waste management, and more.

If **any one of these services crashes** and nobody notices:

- Traffic lights may get stuck → accidents.
- Water pressure drops → fire suppression fails.
- Grid anomalies go undetected → blackouts.

Traditional solutions: a human operator watches dashboards and manually
restarts crashed services. This is slow, error-prone, and impossible at scale.

**Self-healing infrastructure** solves this by having software automatically
detect failures and recover — typically within seconds. This project
demonstrates that concept at the OS-process level using Python.

---

## 3. Architecture

```
┌─────────────────────────────────────────────────────┐
│                   self_healer.py                    │
│  ┌─────────────────────────────────────────────┐    │
│  │           Monitoring Loop (10s)             │    │
│  │                                             │    │
│  │  for each service:                          │    │
│  │    process.poll() ──► None?                 │    │
│  │                     │                       │    │
│  │              YES    │    NO                 │    │
│  │           RUNNING ──┤── CRASHED             │    │
│  │                     │       │               │    │
│  │                     │    log DOWN           │    │
│  │                     │    restart()          │    │
│  │                     │    log RESTART        │    │
│  └─────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────┘
         │                │                │
         ▼                ▼                ▼
  traffic_monitor   water_supply_    power_grid_
     .py            monitor.py       monitor.py
  (subprocess)      (subprocess)     (subprocess)
         │                │                │
         ▼                ▼                ▼
  logs/traffic_     logs/water_      logs/power_grid_
  monitor.log       supply_monitor   monitor.log
                    .log
                                          │
                                          ▼
                                 logs/healing_log.txt
                                          │
                                          ▼
                                    dashboard.py
                                          │
                                          ▼
                                 reports/report.html
```

### Key design decisions

| Decision | Reason |
|---|---|
| `subprocess.Popen` to launch services | Gives us a process handle so we can call `.poll()` to check liveness |
| `process.poll()` instead of OS-level PID scanning | Reliable — avoids PID reuse race conditions; no need for process name matching |
| `psutil` as secondary check | Confirms PID still exists in the OS process table (belt-and-suspenders) |
| Structured log format (`\|` delimited) | Makes `dashboard.py` able to parse log without regex complexity |
| `CREATE_NO_WINDOW` on Windows | Prevents three extra console windows opening for each service |
| Config in `config.json` | Adding a new service requires zero code changes — just a new JSON entry |

---

## 4. Project Structure

```
PRJN26-054/
├── config.json                  ← Service definitions and check interval
├── self_healer.py               ← MAIN: monitoring + auto-restart engine
├── dashboard.py                 ← Log analyser + HTML report generator
├── requirements.txt             ← pip dependencies (just psutil)
│
├── services/
│   ├── traffic_monitor.py       ← Simulated traffic monitoring service
│   ├── water_supply_monitor.py  ← Simulated water supply monitoring service
│   └── power_grid_monitor.py   ← Simulated power grid monitoring service
│
├── logs/
│   ├── healing_log.txt          ← Written by self_healer.py
│   ├── traffic_monitor.log      ← Written by traffic_monitor.py
│   ├── water_supply_monitor.log ← Written by water_supply_monitor.py
│   └── power_grid_monitor.log  ← Written by power_grid_monitor.py
│
└── reports/
    └── report.html              ← Generated by dashboard.py
```

---

## 5. How to Set Up

### Prerequisites

- **Python 3.8 or later** — download from https://python.org
- Windows 10 / 11 (the code is also compatible with Linux/Mac)

### Step 1 — Open a terminal in the project folder

In Windows Explorer, navigate to the `PRJN26-054` folder, then:

```
Shift + Right-click → "Open PowerShell window here"
```

Or use VS Code's integrated terminal.

### Step 2 — (Recommended) Create a virtual environment

```bash
python -m venv venv
venv\Scripts\activate
```

You'll see `(venv)` in your prompt. This keeps project dependencies isolated.

### Step 3 — Install dependencies

```bash
pip install -r requirements.txt
```

This installs `psutil` (the only third-party package used).
Verify it worked:

```bash
python -c "import psutil; print(psutil.__version__)"
```

---

## 6. How to Run

### Run the Self-Healer (main demo)

```bash
python self_healer.py
```

You will see:
1. All three services start.
2. A live dashboard refreshes every 10 seconds.
3. Logs are written to `logs/healing_log.txt`.

**Leave it running for at least 2–3 minutes before stopping.**

To stop: press `Ctrl + C`. The healer gracefully terminates all child services.

### Run an individual service (optional, for testing)

```bash
python services/traffic_monitor.py
python services/water_supply_monitor.py
python services/power_grid_monitor.py
```

Each service runs in a loop and logs to its own file in `logs/`.

### Generate the Dashboard / HTML Report

After running the healer for a few minutes:

```bash
python dashboard.py
```

This prints a statistics table to the terminal and saves `reports/report.html`.
Open `report.html` in any browser to view the styled report.

---

## 7. How to Demo the Self-Healing

This is the most impressive part of the demo — showing a service crash and
automatic recovery in real time.

### Method A — Kill a service via Task Manager (easiest for viva demo)

1. Start `self_healer.py`.
2. Open Windows Task Manager → Details tab.
3. Find one of the `python.exe` processes that corresponds to a service.
   (Look for processes started right after you launched the healer.)
4. Right-click → End Task.
5. Watch the self_healer dashboard — within 10 seconds it will show the
   service as `DOWN`, then immediately show `RUNNING` with a new PID and
   `Restarts: 1`.

### Method B — Kill via command line

Open a **second** terminal and find the PID from the dashboard, then:

```bash
# Windows
taskkill /PID <pid_from_dashboard> /F
```

Again, watch the dashboard recover the service automatically.

### Method C — Make a service exit by itself (code-level demo)

Temporarily add this to any service script (e.g., `traffic_monitor.py`) to
make it crash after 30 seconds:

```python
# Temporary crash simulation — remove after demo
import threading
threading.Timer(30, lambda: os._exit(1)).start()
```

Run the healer. After 30 seconds the service "crashes" and the healer restarts it.

---

## 8. Configuration Reference

`config.json` controls the healer without touching any Python code:

```json
{
    "check_interval_seconds": 10,    // How often to poll each service (seconds)
    "log_file": "logs/healing_log.txt",
    "report_file": "reports/report.html",
    "services": [
        {
            "name": "Traffic Monitor",               // Display name
            "script": "services/traffic_monitor.py", // Path from project root
            "log_file": "logs/traffic_monitor.log",  // Service's own log
            "description": "..."                     // Shown in reports
        }
    ]
}
```

**To add a new service** (e.g., an Emergency Dispatch Monitor):

1. Create `services/emergency_dispatch_monitor.py` (copy one of the existing ones).
2. Add an entry to `config.json` under `"services"`.
3. Restart `self_healer.py`. No other changes needed.

---

## 9. Understanding the Code — Viva Guide

### Q: How does the healer know if a service crashed?

```python
exit_code = process.poll()   # None → still running; integer → exited
```

`subprocess.Popen` gives us a `process` object. Calling `.poll()` checks
whether the OS has returned an exit code for that process. If it returns
`None`, the process is still alive. Any integer return value (0 = clean exit,
non-zero = crash) means the process has ended.

### Q: How does the healer restart a service?

```python
new_proc = subprocess.Popen(
    [sys.executable, script_path],  # python services/traffic_monitor.py
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    creationflags=subprocess.CREATE_NO_WINDOW,  # Windows: no extra console
    cwd=BASE_DIR
)
```

It simply calls `Popen` again with the same script. The OS creates a brand-new
process. The healer stores the new `process` object and new PID in its registry.

### Q: Why use psutil in addition to poll()?

`psutil.pid_exists(pid)` is a belt-and-suspenders check. In rare cases (very
fast crash + PID reuse by another program), `poll()` alone could give a
false "still running" signal. `psutil` verifies the PID at the OS level.

### Q: What is the registry dictionary?

```python
registry = {
    "Traffic Monitor": {
        "process":       <Popen object>,   # the child process handle
        "restart_count": 2,                # how many times restarted
        "start_time":    datetime(...),    # when this instance started
        "status":        "RUNNING",        # RUNNING / DOWN / RESTARTING
        ...
    }
}
```

This is the healer's in-memory source of truth. It is rebuilt fresh every
time `self_healer.py` starts — persistent history lives in `healing_log.txt`.

### Q: What does the log entry format look like?

```
2024-01-15 10:30:01 | INFO     | [START]   Traffic Monitor | PID=4521 | Script=services/traffic_monitor.py
2024-01-15 10:30:11 | DEBUG    | [CHECK]   Traffic Monitor | STATUS=RUNNING | PID=4521
2024-01-15 10:30:21 | WARNING  | [DOWN]    Traffic Monitor | STATUS=CRASHED | PID=4521 | ExitCode=1
2024-01-15 10:30:22 | INFO     | [RESTART] Traffic Monitor | STATUS=RESTARTED | NewPID=4580 | RestartCount=1
```

`dashboard.py` parses these tags (`[START]`, `[DOWN]`, `[RESTART]`) to build
the statistics report.

---

## 10. Real-World Comparison (Kubernetes)

| Concept | This Project | Kubernetes |
|---|---|---|
| What is monitored | OS processes | Docker containers in Pods |
| Liveness check | `process.poll()` | Liveness Probe (HTTP/TCP/exec) |
| Failure detection time | `check_interval_seconds` (10 s) | `periodSeconds` in probe config |
| Auto-restart | `subprocess.Popen()` | ReplicaSet controller |
| Restart policy | Always restart | `Always`, `OnFailure`, `Never` |
| Restart backoff | 1-second sleep before retry | Exponential backoff (10 s → 20 s → 40 s...) |
| Config without code change | `config.json` | Kubernetes YAML manifests |
| Logging | `logging` module → .txt file | `kubectl logs`, ELK/Loki stack |
| Dashboard | Terminal + HTML report | Kubernetes Dashboard, Prometheus/Grafana |

The fundamental algorithm is identical: **detect → log → restart → repeat**.
Kubernetes adds distributed scheduling, rolling updates, and resource limits
on top of that same core loop.

---

## 11. Screenshots Guide

Take screenshots of these states for your project report:

1. **Initial startup** — all three services show `RUNNING` with restart count 0.
2. **Mid-run dashboard** — services running, uptime counters ticking.
3. **Service DOWN** — after killing a service via Task Manager, capture the
   dashboard showing `DOWN` in red within one check cycle.
4. **Auto-restart** — next dashboard refresh shows the service back to `RUNNING`
   with `Restarts: 1`.
5. **Log file** — open `logs/healing_log.txt` in Notepad and screenshot the
   `[DOWN]` and `[RESTART]` entries.
6. **HTML Report** — open `reports/report.html` in a browser after running
   `dashboard.py`. Shows uptime percentages and crash counts in a styled table.

---

## 12. Troubleshooting

| Problem | Solution |
|---|---|
| `ModuleNotFoundError: No module named 'psutil'` | Run `pip install psutil` |
| Dashboard shows colours as weird characters | Use Windows Terminal or VS Code terminal (not old CMD) |
| Services restart immediately (restart count grows fast) | Check the `services/` path in `config.json` — script may not exist |
| `healing_log.txt` is empty | Make sure `self_healer.py` ran for at least one full cycle (10 s) |
| HTML report shows "No data" | Run `self_healer.py` first, then `dashboard.py` |
| `python: command not found` | Use `py` instead of `python` on some Windows installs |

---

*Project ID: PRJN26-054 | AI-Driven Self-Healing Cloud for Smart City | BCA Final Year*
