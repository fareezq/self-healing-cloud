"""
Kill Service — Viva Demo Helper
================================
This script is used ONLY during the live demonstration to manually crash one
of the Smart City services so the self-healer can be seen recovering it.

Usage (run in a SECOND terminal while self_healer.py is running):
    python kill_service.py                    ← interactive menu
    python kill_service.py "Traffic Monitor"  ← kill by name directly

How it works:
  1. Reads the PID of each service from healing_log.txt (latest [START] entry).
  2. Calls psutil.Process(pid).terminate() to force-stop that process.
  3. Returns to the self_healer's terminal — within one check cycle (≤10 s)
     the healer will detect the crash and restart the service.

This is equivalent to running `taskkill /PID <n> /F` but friendlier for demos.

Author : Smart City Project — BCA Final Year
"""

import os
import re
import sys
import json

try:
    import psutil
except ImportError:
    print("[ERROR] psutil not installed. Run: pip install psutil")
    sys.exit(1)

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


# ──────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────

def load_service_names() -> list:
    """Return list of service names from config.json."""
    if not os.path.exists(CONFIG_PATH):
        return []
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        cfg = json.load(fh)
    return [s["name"] for s in cfg.get("services", [])]


def find_latest_pid(log_path: str, service_name: str) -> int | None:
    """
    Scan healing_log.txt in reverse to find the most recent [START] or
    [RESTART] entry for `service_name` and extract the PID from it.

    Log lines look like:
        2024-01-15 10:30:01 | INFO     | [START]   Traffic Monitor | PID=4521 | ...
        2024-01-15 10:30:22 | INFO     | [RESTART] Traffic Monitor | STATUS=RESTARTED | NewPID=4580 | ...
    """
    if not os.path.exists(log_path):
        return None

    latest_pid  = None
    pid_pattern = re.compile(r"(?:NewPID|PID)=(\d+)")

    with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.readlines()

    # Scan from the bottom (most recent) upward
    for line in reversed(lines):
        if service_name in line and ("[START]" in line or "[RESTART]" in line):
            m = pid_pattern.search(line)
            if m:
                latest_pid = int(m.group(1))
                break

    return latest_pid


def kill_pid(pid: int, service_name: str):
    """Terminate the process with the given PID using psutil."""
    try:
        proc = psutil.Process(pid)
        proc_name = proc.name()         # e.g. "python.exe"
        proc.terminate()                # sends SIGTERM / TerminateProcess on Windows
        print(f"\n  [KILLED] {service_name}")
        print(f"           PID {pid} ({proc_name}) terminated.")
        print(f"\n  Switch to the self_healer terminal — it will auto-restart")
        print(f"  '{service_name}' within the next check cycle (≤10 seconds).\n")
    except psutil.NoSuchProcess:
        print(f"\n  [INFO] PID {pid} is not running. The service may have already stopped.")
    except psutil.AccessDenied:
        print(f"\n  [ERROR] Access denied killing PID {pid}.")
        print("           Try running this script as Administrator.")
    except Exception as exc:
        print(f"\n  [ERROR] Could not kill PID {pid}: {exc}")


# ──────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────

def main():
    """
    Interactive or command-line mode for killing a service.
    """
    # Locate the healing log
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            cfg = json.load(fh)
        log_file = os.path.join(BASE_DIR, cfg.get("log_file", "logs/healing_log.txt"))
    else:
        log_file = os.path.join(BASE_DIR, "logs/healing_log.txt")

    service_names = load_service_names()

    if not service_names:
        print("[ERROR] No services found in config.json.")
        sys.exit(1)

    # ── Command-line argument mode ────────────────────────────────
    if len(sys.argv) > 1:
        target = " ".join(sys.argv[1:]).strip()
        # Case-insensitive partial match
        matches = [s for s in service_names if target.lower() in s.lower()]
        if not matches:
            print(f"[ERROR] No service matching '{target}'.")
            print(f"        Available: {', '.join(service_names)}")
            sys.exit(1)
        service_name = matches[0]

    # ── Interactive menu mode ─────────────────────────────────────
    else:
        print("\n  ╔══════════════════════════════════════════╗")
        print("  ║   Kill Service — Self-Healing Demo Tool  ║")
        print("  ╚══════════════════════════════════════════╝")
        print()
        print("  Make sure self_healer.py is running in another terminal.")
        print()
        for idx, name in enumerate(service_names, 1):
            print(f"  [{idx}] {name}")
        print(f"  [0] Cancel")
        print()

        choice = input("  Enter number to kill: ").strip()
        if choice == "0" or not choice.isdigit():
            print("  Cancelled.")
            sys.exit(0)

        idx = int(choice)
        if idx < 1 or idx > len(service_names):
            print("  Invalid choice.")
            sys.exit(1)

        service_name = service_names[idx - 1]

    # ── Find PID and kill ─────────────────────────────────────────
    print(f"\n  Looking up PID for '{service_name}' in {log_file} ...")
    pid = find_latest_pid(log_file, service_name)

    if pid is None:
        print(f"  [ERROR] Could not find a PID for '{service_name}' in the log.")
        print("          Make sure self_healer.py has been running.")
        sys.exit(1)

    print(f"  Found PID: {pid}")
    confirm = input(f"  Confirm kill '{service_name}' (PID {pid})? [y/N]: ").strip().lower()

    if confirm != "y":
        print("  Aborted.")
        sys.exit(0)

    kill_pid(pid, service_name)


if __name__ == "__main__":
    main()
