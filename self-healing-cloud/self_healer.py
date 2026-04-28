"""
Self-Healing Monitor — AI-Driven Self-Healing Cloud for Smart City
===================================================================
This is the core engine of the project.  It continuously monitors every
Smart City service process and automatically restarts any that crash or stop.

Real-world analogy
------------------
Kubernetes does exactly this at container level — if a Pod crashes, the
ReplicaSet controller brings a new one up automatically.  We replicate that
same concept here at the OS-process level using Python's subprocess module.

How it works
------------
1.  Read service definitions from config.json.
2.  Start all services as child processes (subprocess.Popen).
3.  Every `check_interval_seconds`, call process.poll():
       - Returns None  →  process is STILL RUNNING ✓
       - Returns int   →  process HAS EXITED (crashed or finished) ✗
4.  If a process exited → log the failure → restart → log the new PID.
5.  Print a live dashboard table to the terminal on every cycle.

Author : Smart City Project — BCA Final Year
"""

import os
import sys
import json
import time
import logging
import subprocess
from datetime import datetime

# Ensure Unicode displays correctly in Windows terminals (cp1252 -> utf-8)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# psutil gives us extra process info (CPU, memory) on top of subprocess
try:
    import psutil
except ImportError:
    print("[ERROR] 'psutil' is not installed.")
    print("        Run:  pip install psutil")
    sys.exit(1)


# ══════════════════════════════════════════════════════════════
# ANSI colour codes — make the terminal dashboard look nice.
# os.system('') enables ANSI processing on Windows 10+.
# ══════════════════════════════════════════════════════════════
os.system('')           # Enable ANSI escape codes in Windows CMD / PowerShell

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

# ══════════════════════════════════════════════════════════════
# Paths
# ══════════════════════════════════════════════════════════════
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


# ──────────────────────────────────────────────────────────────
# STEP 1 — Load Configuration
# ──────────────────────────────────────────────────────────────

def load_config(config_path: str) -> dict:
    """
    Read and parse config.json.

    Returns the configuration dictionary.
    Exits immediately if the file is missing or malformed — there is
    nothing useful the healer can do without its service list.
    """
    if not os.path.exists(config_path):
        print(f"[FATAL] config.json not found at: {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as fh:
        try:
            return json.load(fh)
        except json.JSONDecodeError as exc:
            print(f"[FATAL] config.json is invalid JSON: {exc}")
            sys.exit(1)


# ──────────────────────────────────────────────────────────────
# STEP 2 — Configure the Healer's own logger
# ──────────────────────────────────────────────────────────────

def setup_logger(log_file_path: str) -> logging.Logger:
    """
    Set up a logger that writes structured entries to healing_log.txt
    AND prints to the terminal.

    The structured format ( | delimited fields ) is designed so that
    dashboard.py can parse it with simple string operations.
    """
    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    logger = logging.getLogger("SelfHealer")
    logger.setLevel(logging.DEBUG)

    # Log format: timestamp | LEVEL | message
    # We keep LEVEL as fixed-width (8 chars) for easy parsing later
    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # File handler — append mode so we keep history across healer restarts
    fh = logging.FileHandler(log_file_path, mode="a", encoding="utf-8")
    fh.setFormatter(fmt)

    # Stream handler — shows logs below the dashboard in the terminal
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    sh.setLevel(logging.WARNING)   # Only warnings+ to terminal (less noise)

    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


# ──────────────────────────────────────────────────────────────
# STEP 3 — Start a service process
# ──────────────────────────────────────────────────────────────

def start_service(service_cfg: dict, logger: logging.Logger) -> subprocess.Popen:
    """
    Launch a service script as a child process.

    Uses sys.executable so the same Python interpreter that runs the
    healer also runs the services — no PATH issues.

    subprocess.PIPE captures stdout/stderr (services log to their own
    files so we don't need to process this output here, but capturing
    prevents it from mixing with the healer's terminal output).

    On Windows we pass CREATE_NO_WINDOW to avoid extra console windows
    popping up for each service.

    Returns the Popen object; .poll() on it later tells us if it's alive.
    """
    script = os.path.join(BASE_DIR, service_cfg["script"])

    if not os.path.exists(script):
        logger.error(f"[CONFIG] Script not found: {script}")
        return None

    # creationflags is Windows-only; on other OS it is ignored (but safe to pass 0)
    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0

    process = subprocess.Popen(
        [sys.executable, script],          # e.g.  python services/traffic_monitor.py
        stdout=subprocess.PIPE,            # capture service stdout
        stderr=subprocess.PIPE,            # capture service stderr
        creationflags=creation_flags,
        cwd=BASE_DIR                       # run from project root so relative paths work
    )

    logger.info(
        f"[START] {service_cfg['name']} | PID={process.pid} | "
        f"Script={service_cfg['script']}"
    )
    return process


# ──────────────────────────────────────────────────────────────
# STEP 4 — Check process health
# ──────────────────────────────────────────────────────────────

def is_process_running(process: subprocess.Popen) -> bool:
    """
    Return True if the child process is still alive.

    process.poll() is the primary check:
      - None  → still running
      - int   → exited (exit code)

    We also verify with psutil.pid_exists() as a belt-and-suspenders
    check — covers edge cases where the OS has recycled the PID.
    """
    if process is None:
        return False

    exit_code = process.poll()
    if exit_code is not None:
        # Process has ended — exit_code tells us how (0 = clean, non-0 = crash)
        return False

    # Double-check: psutil confirms the PID is still registered by the OS
    try:
        return psutil.pid_exists(process.pid)
    except Exception:
        # If psutil fails for any reason, trust the poll() result (None = running)
        return True


def get_process_stats(process: subprocess.Popen) -> dict:
    """
    Use psutil to fetch CPU and memory usage of the child process.

    Returns a dict with cpu_pct and mem_mb, or None values on error.
    We use this in the dashboard for richer display.
    """
    stats = {"cpu_pct": None, "mem_mb": None}
    if process is None:
        return stats

    try:
        proc = psutil.Process(process.pid)
        # cpu_percent(interval=None) returns usage since last call — fast
        stats["cpu_pct"] = proc.cpu_percent(interval=None)
        stats["mem_mb"]  = round(proc.memory_info().rss / (1024 * 1024), 1)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        # Process may have just died between our poll() check and here — fine
        pass
    return stats


# ──────────────────────────────────────────────────────────────
# STEP 5 — Terminal Dashboard
# ──────────────────────────────────────────────────────────────

def print_dashboard(registry: dict, cycle: int, check_interval: int):
    """
    Clear the terminal and print a live status table.

    registry is a dict:  service_name → {process, restart_count, start_time,
                                          last_checked, status}
    """
    # Clear terminal — 'cls' on Windows, 'clear' on Linux/Mac
    os.system("cls" if os.name == "nt" else "clear")

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    width   = 80

    # Header
    print(f"{BOLD}{CYAN}{'=' * width}{RESET}")
    print(f"{BOLD}{CYAN}{'  AI-DRIVEN SELF-HEALING CLOUD -- SMART CITY MONITOR':^{width}}{RESET}")
    print(f"{BOLD}{CYAN}{'=' * width}{RESET}")
    print(f"  Time  : {now_str}   |   Cycle #{cycle}   |   "
          f"Check every {check_interval}s")
    print(f"{'-' * width}")

    # Column Headers
    print(
        f"  {'Service Name':<28} {'Status':^10} {'PID':>7} "
        f"{'Restarts':>9} {'Uptime':>10} {'Mem MB':>8}"
    )
    print(f"{'-' * width}")

    # ── Service Rows ─────────────────────────────────────────────
    for name, info in registry.items():
        status   = info["status"]
        process  = info["process"]
        restarts = info["restart_count"]

        # Colour-code status
        if status == "RUNNING":
            status_str = f"{GREEN}{status:^10}{RESET}"
        elif status == "DOWN":
            status_str = f"{RED}{status:^10}{RESET}"
        else:
            status_str = f"{YELLOW}{status:^10}{RESET}"  # RESTARTING

        # PID (None if process is None / not yet started)
        pid_str = str(process.pid) if process else "---"

        # Uptime since last (re)start
        start  = info.get("start_time")
        if start and status == "RUNNING":
            elapsed_s = int((datetime.now() - start).total_seconds())
            h, rem    = divmod(elapsed_s, 3600)
            m, s      = divmod(rem, 60)
            uptime    = f"{h:02d}:{m:02d}:{s:02d}"
        else:
            uptime = "--:--:--"

        # Memory from psutil
        stats  = get_process_stats(process) if status == "RUNNING" else {}
        mem_mb = f"{stats.get('mem_mb', '--')}" if stats.get("mem_mb") else "--"

        print(
            f"  {name:<28} {status_str} {pid_str:>7} "
            f"{restarts:>9} {uptime:>10} {mem_mb:>8}"
        )

    print(f"{'-' * width}")
    print(f"  {BOLD}Total services: {len(registry)}{RESET}   |   "
          f"Press Ctrl+C to stop the healer.")
    print(f"{'=' * width}")
    print()


# ──────────────────────────────────────────────────────────────
# STEP 6 — Main Self-Healing Loop
# ──────────────────────────────────────────────────────────────

def run_healer(config: dict, logger: logging.Logger):
    """
    Core monitoring loop — the heart of the self-healing system.

    Algorithm
    ---------
    1. Initial startup: launch every service and record it in registry.
    2. Loop:
       a. For each service: call is_process_running().
       b. If running  → log CHECK event (DEBUG level, avoids log spam).
       c. If NOT running → log DOWN event → restart → log RESTART event.
       d. Refresh dashboard.
       e. Sleep for check_interval_seconds.
    """
    services       = config["services"]
    check_interval = config.get("check_interval_seconds", 10)

    # ── Registry: tracks state for each service ──────────────────
    # Key:   service name (string)
    # Value: dict with process handle + metadata
    registry = {}

    logger.info("=" * 60)
    logger.info("Self-Healer STARTED — Initialising Smart City services")
    logger.info(f"Managing {len(services)} services | "
                f"Check interval: {check_interval}s")
    logger.info("=" * 60)

    # ── Initial startup: launch all services ─────────────────────
    for svc in services:
        proc = start_service(svc, logger)
        registry[svc["name"]] = {
            "process":       proc,
            "script":        svc["script"],
            "restart_count": 0,
            "start_time":    datetime.now() if proc else None,
            "last_checked":  datetime.now(),
            "status":        "RUNNING" if proc else "DOWN",
        }
        time.sleep(0.5)     # Stagger startups slightly to reduce I/O spike

    cycle = 1

    # ── Main monitoring loop ──────────────────────────────────────
    while True:
        for svc in services:
            name = svc["name"]
            info = registry[name]
            now  = datetime.now()

            info["last_checked"] = now

            # ── CHECK: is the process still alive? ────────────────
            if is_process_running(info["process"]):
                # Process is healthy — log at DEBUG so the log file doesn't
                # fill up with thousands of CHECK entries (only visible in file)
                logger.debug(
                    f"[CHECK] {name} | STATUS=RUNNING | "
                    f"PID={info['process'].pid}"
                )
                info["status"] = "RUNNING"

            else:
                # ── FAILURE DETECTED ──────────────────────────────
                old_pid = info["process"].pid if info["process"] else "N/A"
                exit_code = info["process"].poll() if info["process"] else "N/A"

                logger.warning(
                    f"[DOWN] {name} | STATUS=CRASHED | "
                    f"PID={old_pid} | ExitCode={exit_code}"
                )
                info["status"] = "RESTARTING"

                # ── AUTO-RESTART ───────────────────────────────────
                # Wait a moment before restarting to avoid tight restart loops
                # (same reason Kubernetes has backoff delays)
                time.sleep(1)

                new_proc = start_service(svc, logger)

                if new_proc:
                    info["process"]       = new_proc
                    info["restart_count"] += 1
                    info["start_time"]    = datetime.now()
                    info["status"]        = "RUNNING"

                    logger.info(
                        f"[RESTART] {name} | STATUS=RESTARTED | "
                        f"NewPID={new_proc.pid} | "
                        f"RestartCount={info['restart_count']}"
                    )
                else:
                    # start_service() returned None (script path bad, etc.)
                    info["status"] = "DOWN"
                    logger.error(
                        f"[ERROR] {name} | Failed to restart | "
                        f"Check script path in config.json"
                    )

        # ── Update dashboard every cycle ──────────────────────────
        print_dashboard(registry, cycle, check_interval)
        logger.info(
            f"[CYCLE] #{cycle} complete | "
            f"Next check in {check_interval}s"
        )

        cycle += 1
        time.sleep(check_interval)


# ──────────────────────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────────────────────

def main():
    """
    Entry point for the self-healer.

    Loads config, sets up logging, and starts the monitoring loop.
    Handles Ctrl+C gracefully and terminates all child processes
    on shutdown — leaves no zombie processes behind.
    """
    config_path = os.path.join(BASE_DIR, "config.json")
    config      = load_config(config_path)

    log_file    = os.path.join(BASE_DIR, config.get("log_file", "logs/healing_log.txt"))
    logger      = setup_logger(log_file)

    print(f"\n{BOLD}{GREEN}  Smart City Self-Healing Monitor starting...{RESET}\n")
    print(f"  Config   : {config_path}")
    print(f"  Heal Log : {log_file}")
    print(f"  Services : {len(config['services'])}")
    print()

    try:
        run_healer(config, logger)

    except KeyboardInterrupt:
        # ── Clean shutdown ────────────────────────────────────────
        logger.info("[SHUTDOWN] Self-Healer stopped by user (Ctrl+C).")
        print(f"\n{BOLD}{YELLOW}  Shutting down — terminating all services...{RESET}")

        # We need to re-build the registry reference to terminate processes.
        # Since run_healer is interrupted, we use psutil to find and kill
        # any child processes of this script.
        current = psutil.Process(os.getpid())
        for child in current.children(recursive=True):
            try:
                child.terminate()
                print(f"  Terminated PID {child.pid}")
            except psutil.NoSuchProcess:
                pass

        print(f"{BOLD}{GREEN}  All services stopped. Goodbye.{RESET}\n")


if __name__ == "__main__":
    main()
