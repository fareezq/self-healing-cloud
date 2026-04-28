"""
Setup Check -- Pre-flight Verification
======================================
Run this ONCE before starting the project to verify that:
  1. Python version is 3.8 or higher.
  2. psutil is installed.
  3. All service scripts exist at the paths defined in config.json.
  4. The logs/ and reports/ directories are writable.

Usage:
    python setup_check.py

If everything is OK you'll see a green "READY" message and can proceed
to run self_healer.py.

Author : Smart City Project -- BCA Final Year
"""

import sys
import os
import json

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

PASS = "\033[92m[PASS]\033[0m"
FAIL = "\033[91m[FAIL]\033[0m"

os.system('')   # Enable ANSI on Windows

all_ok = True


def check(label: str, condition: bool, fix: str = ""):
    """Print a PASS/FAIL line and track overall status."""
    global all_ok
    status = PASS if condition else FAIL
    print(f"  {status}  {label}")
    if not condition:
        all_ok = False
        if fix:
            print(f"         => {fix}")


def main():
    print()
    print("  +---------------------------------------------+")
    print("  |  Smart City Self-Healer -- Setup Check      |")
    print("  +---------------------------------------------+")
    print()

    # 1. Python version
    major, minor = sys.version_info[:2]
    check(
        f"Python version: {major}.{minor}  (need >= 3.8)",
        (major, minor) >= (3, 8),
        fix="Download Python 3.8+ from https://python.org"
    )

    # 2. psutil installed
    try:
        import psutil
        check(f"psutil {psutil.__version__} installed", True)
    except ImportError:
        check("psutil installed", False, fix="Run: pip install psutil")

    # 3. config.json present and valid
    config_ok = os.path.exists(CONFIG_PATH)
    check("config.json found", config_ok,
          fix="Make sure config.json is in the project root folder")

    cfg = {}
    if config_ok:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            try:
                cfg = json.load(fh)
                check("config.json is valid JSON", True)
            except json.JSONDecodeError as exc:
                check(f"config.json is valid JSON  [{exc}]", False,
                      fix="Fix the JSON syntax error in config.json")

        # 4. Service scripts exist
        print()
        print("  Checking service scripts:")
        for svc in cfg.get("services", []):
            script = os.path.join(BASE_DIR, svc["script"])
            check(
                f"  {svc['name']}  ->  {svc['script']}",
                os.path.exists(script),
                fix=f"Create or restore the file: {script}"
            )

    # 5. Directory writability
    print()
    print("  Checking directories:")
    for d in ["logs", "reports"]:
        dir_path  = os.path.join(BASE_DIR, d)
        os.makedirs(dir_path, exist_ok=True)
        test_file = os.path.join(dir_path, ".write_test")
        try:
            with open(test_file, "w") as fh:
                fh.write("test")
            os.remove(test_file)
            check(f"  {d}/ is writable", True)
        except OSError as exc:
            check(f"  {d}/ is writable  [{exc}]", False,
                  fix=f"Check folder permissions for: {dir_path}")

    # Result
    print()
    if all_ok:
        print("  \033[92m\033[1m  ALL CHECKS PASSED -- You are ready!\033[0m")
        print()
        print("  Next steps:")
        print("  1.  python self_healer.py       <- start the monitor")
        print("  2.  python kill_service.py      <- (in another terminal) demo a crash")
        print("  3.  python dashboard.py         <- generate the HTML report")
    else:
        print("  \033[91m\033[1m  SOME CHECKS FAILED -- Fix the issues above before running.\033[0m")

    print()


if __name__ == "__main__":
    main()
