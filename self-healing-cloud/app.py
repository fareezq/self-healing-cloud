"""
Smart City Self-Healing Cloud -- GUI Dashboard  (app.py)
=========================================================
A tkinter-based graphical interface for the AI-Driven Self-Healing Cloud project.

Features:
  - Start / Stop the self-healing monitor with one click.
  - Live service status cards with colour indicators (green = RUNNING, red = DOWN).
  - Per-service "Kill" button to crash a service and watch it auto-recover (viva demo).
  - Real-time log viewer that tails healing_log.txt with syntax colouring.
  - Summary statistics: health checks, crashes, restarts.
  - "Generate Report" and "Open in Browser" buttons for the HTML report.

This file is INDEPENDENT -- it does NOT modify self_healer.py, dashboard.py,
or any service script. It re-implements the monitoring logic internally and
writes to the same healing_log.txt so dashboard.py still works afterwards.

Run:
    python app.py          (from inside self-healing-cloud/)

Requirements: Python 3.8+, psutil  (pip install psutil)

Author : Smart City Project -- BCA Final Year
"""

import os
import sys
import json
import time
import logging
import threading
import subprocess
import webbrowser
from datetime import datetime
import tkinter as tk
from tkinter import scrolledtext, messagebox

# ── Dependency check (show GUI error instead of crashing in terminal) ─────────
try:
    import psutil
except ImportError:
    _r = tk.Tk()
    _r.withdraw()
    messagebox.showerror(
        "Missing Dependency",
        "psutil is not installed.\n\nOpen a terminal and run:\n  pip install psutil"
    )
    _r.destroy()
    sys.exit(1)

# ── Base path (same folder as this script) ────────────────────────────────────
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

# ── Colour palette (matches the HTML report -- GitHub dark theme) ─────────────
BG         = "#0d1117"   # window background
PANEL      = "#161b22"   # panel / card background
HEADER_BG  = "#21262d"   # header strips
BORDER     = "#30363d"   # separator lines
ACCENT     = "#58a6ff"   # blue accent (labels, headings)
GREEN      = "#3fb950"   # RUNNING status
RED        = "#f85149"   # DOWN / crash status
YELLOW     = "#d29922"   # RESTARTING / warning status
TEXT       = "#e6edf3"   # primary text
MUTED      = "#8b949e"   # secondary / dim text
BTN_BG     = "#21262d"   # button background
BTN_HOV    = "#30363d"   # button hover


# ══════════════════════════════════════════════════════════════════════════════
# Main GUI Application Class
# ══════════════════════════════════════════════════════════════════════════════

class SmartCityApp:
    """
    Main application class.

    Responsibilities:
      - Build and display the tkinter window.
      - Run the health-check loop in a daemon background thread.
      - Tail healing_log.txt in a second daemon thread.
      - Refresh all UI widgets every second from a thread-safe registry dict.
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self._configure_window()

        # ── Shared state (read by UI thread, written by monitor thread) ───────
        self.registry: dict    = {}    # service_name -> {process, status, ...}
        self.lock               = threading.Lock()
        self.is_healing: bool  = False
        self.cycle_count: int  = 0
        self.total_crashes: int = 0
        self.total_restarts: int = 0

        # ── Load config.json ──────────────────────────────────────────────────
        self.config         = self._load_config()
        self.services       = self.config.get("services", [])
        self.check_interval = self.config.get("check_interval_seconds", 10)

        # ── Logger (writes to healing_log.txt in the same format as self_healer) ─
        log_rel            = self.config.get("log_file", "logs/healing_log.txt")
        self.log_path      = os.path.join(BASE_DIR, log_rel)
        self.logger        = self._setup_logger(self.log_path)
        self._log_file_pos = 0   # byte offset for log tailer thread

        # ── Build UI ──────────────────────────────────────────────────────────
        self._build_titlebar()
        self._build_controls()
        self._build_main_area()
        self._build_statusbar()

        # ── Start background helpers ───────────────────────────────────────────
        self._start_log_tailer()   # reads new lines from log file every 0.5 s
        self._refresh_ui()         # schedules itself every 1 s on main thread

        # ── Graceful close ─────────────────────────────────────────────────────
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ──────────────────────────────────────────────────────────────────────────
    # Window & Core Setup
    # ──────────────────────────────────────────────────────────────────────────

    def _configure_window(self):
        """Title, size, background colour, DPI awareness."""
        self.root.title("Smart City -- AI Self-Healing Cloud Dashboard")
        self.root.geometry("1100x720")
        self.root.minsize(900, 620)
        self.root.configure(bg=BG)
        try:                              # make text crisp on HiDPI displays
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    def _load_config(self) -> dict:
        """Read config.json; pop a dialog and exit on any error."""
        if not os.path.exists(CONFIG_PATH):
            messagebox.showerror("Config Missing",
                                 f"config.json not found:\n{CONFIG_PATH}")
            self.root.destroy(); sys.exit(1)
        try:
            with open(CONFIG_PATH, encoding="utf-8") as fh:
                return json.load(fh)
        except json.JSONDecodeError as exc:
            messagebox.showerror("Config Invalid", f"JSON error:\n{exc}")
            self.root.destroy(); sys.exit(1)

    def _setup_logger(self, log_path: str) -> logging.Logger:
        """
        Logger that appends to healing_log.txt.
        Uses the same '| delimited' format as self_healer.py so
        dashboard.py can still parse it without changes.
        """
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        logger = logging.getLogger("SelfHealerApp")
        if not logger.handlers:           # avoid duplicate handlers on reload
            logger.setLevel(logging.DEBUG)
            fmt = logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S"
            )
            fh = logging.FileHandler(log_path, mode="a", encoding="utf-8")
            fh.setFormatter(fmt)
            logger.addHandler(fh)
        return logger

    # ──────────────────────────────────────────────────────────────────────────
    # UI Builders
    # ──────────────────────────────────────────────────────────────────────────

    def _btn(self, parent, text, cmd, bg=BTN_BG, fg=TEXT, **kw) -> tk.Button:
        """Factory: flat, styled button used throughout the app."""
        return tk.Button(parent, text=text, command=cmd,
                         bg=bg, fg=fg, relief=tk.FLAT,
                         font=("Segoe UI", 9, "bold"),
                         padx=12, pady=5,
                         activebackground=BTN_HOV, activeforeground=TEXT,
                         cursor="hand2", **kw)

    def _section_header(self, parent, title: str) -> tk.Frame:
        """Coloured bar used as a section heading. Returns the bar Frame."""
        bar = tk.Frame(parent, bg=HEADER_BG, pady=5)
        bar.pack(fill=tk.X, pady=(8, 0))
        tk.Label(bar, text=title, bg=HEADER_BG, fg=ACCENT,
                 font=("Segoe UI", 9, "bold"), padx=10).pack(side=tk.LEFT)
        return bar

    # -- Title bar ---------------------------------------------------------------

    def _build_titlebar(self):
        bar = tk.Frame(self.root, bg=HEADER_BG, height=58)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)

        tk.Label(bar, text="AI-Driven Self-Healing Cloud",
                 bg=HEADER_BG, fg=ACCENT,
                 font=("Segoe UI", 15, "bold")).pack(side=tk.LEFT, padx=18, pady=8)
        tk.Label(bar, text="Smart City Infrastructure Monitor",
                 bg=HEADER_BG, fg=MUTED,
                 font=("Segoe UI", 10)).pack(side=tk.LEFT, pady=8)

        # Status badge (top-right)
        self.badge_var = tk.StringVar(value="  IDLE  ")
        self.badge_lbl = tk.Label(bar, textvariable=self.badge_var,
                                   bg=BORDER, fg=MUTED,
                                   font=("Segoe UI", 9, "bold"),
                                   padx=10, pady=4)
        self.badge_lbl.pack(side=tk.RIGHT, padx=18, pady=12)

    # -- Control row -------------------------------------------------------------

    def _build_controls(self):
        bar = tk.Frame(self.root, bg=PANEL, pady=8)
        bar.pack(fill=tk.X)
        inner = tk.Frame(bar, bg=PANEL)
        inner.pack(side=tk.LEFT, padx=16)

        self.btn_start = self._btn(inner, "  Start Healer  ",
                                    self._start_healing,
                                    bg="#1a7f37", fg="white")
        self.btn_start.pack(side=tk.LEFT, padx=4)

        self.btn_stop = self._btn(inner, "  Stop Healer  ",
                                   self._stop_healing,
                                   bg="#b62324", fg="white",
                                   state=tk.DISABLED)
        self.btn_stop.pack(side=tk.LEFT, padx=4)

        tk.Frame(inner, bg=BORDER, width=2, height=28).pack(
            side=tk.LEFT, padx=10)

        self._btn(inner, "  Generate Report  ",
                  self._generate_report).pack(side=tk.LEFT, padx=4)
        self._btn(inner, "  Open in Browser  ",
                  self._open_report).pack(side=tk.LEFT, padx=4)

        self.cycle_var = tk.StringVar(value="Cycle: --")
        tk.Label(bar, textvariable=self.cycle_var, bg=PANEL, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side=tk.RIGHT, padx=20)

    # -- Two-column main area ----------------------------------------------------

    def _build_main_area(self):
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill=tk.BOTH, expand=True, padx=10, pady=(4, 0))

        # Left column: services + stats (fixed width 460 px)
        self.left_col = tk.Frame(outer, bg=BG, width=460)
        self.left_col.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 6))
        self.left_col.pack_propagate(False)

        # Right column: log viewer (fills remaining width)
        right_col = tk.Frame(outer, bg=BG)
        right_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._build_services_panel(self.left_col)
        self._build_stats_panel(self.left_col)
        self._build_log_panel(right_col)

    # -- Services panel ----------------------------------------------------------

    def _build_services_panel(self, parent):
        """
        One row per service:
          [dot]  Name  STATUS  PID  Restarts  [Kill]
        Widgets are stored in self.svc_widgets so _refresh_ui can update them.
        """
        self._section_header(parent, "SERVICE STATUS")
        self.svc_widgets: dict = {}
        container = tk.Frame(parent, bg=PANEL)
        container.pack(fill=tk.X)

        for svc in self.services:
            name = svc["name"]
            row  = tk.Frame(container, bg=PANEL, pady=7, padx=10)
            row.pack(fill=tk.X)

            # Coloured circle indicator
            canvas = tk.Canvas(row, width=14, height=14,
                               bg=PANEL, highlightthickness=0)
            canvas.pack(side=tk.LEFT, padx=(0, 8))
            dot = canvas.create_oval(2, 2, 12, 12, fill=MUTED, outline="")

            # Service name label
            tk.Label(row, text=name, bg=PANEL, fg=TEXT,
                     font=("Segoe UI", 9, "bold"),
                     width=24, anchor="w").pack(side=tk.LEFT)

            # Status text (RUNNING / DOWN / RESTARTING / IDLE)
            status_var = tk.StringVar(value="IDLE")
            status_lbl = tk.Label(row, textvariable=status_var,
                                   bg=PANEL, fg=MUTED,
                                   font=("Segoe UI", 9, "bold"), width=12)
            status_lbl.pack(side=tk.LEFT)

            # PID
            pid_var = tk.StringVar(value="PID: ---")
            tk.Label(row, textvariable=pid_var, bg=PANEL, fg=MUTED,
                     font=("Consolas", 8), width=10).pack(side=tk.LEFT)

            # Restart count
            restart_var = tk.StringVar(value="Restarts: 0")
            tk.Label(row, textvariable=restart_var, bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 8), width=12).pack(side=tk.LEFT)

            # Kill button (enabled only when service is running -- for demo)
            kill_btn = self._btn(row, "Kill",
                                  lambda n=name: self._kill_service(n),
                                  bg="#3a1010", fg=RED,
                                  state=tk.DISABLED)
            kill_btn.pack(side=tk.RIGHT, padx=4)

            # Thin separator
            tk.Frame(container, bg=BORDER, height=1).pack(fill=tk.X, padx=10)

            self.svc_widgets[name] = {
                "canvas":      canvas, "dot":         dot,
                "status_var":  status_var, "status_lbl":  status_lbl,
                "pid_var":     pid_var,    "restart_var": restart_var,
                "kill_btn":    kill_btn,
            }

    # -- Statistics panel --------------------------------------------------------

    def _build_stats_panel(self, parent):
        """Three big-number cards below the service list."""
        self._section_header(parent, "STATISTICS")
        frame = tk.Frame(parent, bg=PANEL, pady=10)
        frame.pack(fill=tk.X)

        self.stat_checks   = tk.StringVar(value="0")
        self.stat_crashes  = tk.StringVar(value="0")
        self.stat_restarts = tk.StringVar(value="0")

        def card(label_text, var, color):
            col = tk.Frame(frame, bg=PANEL)
            col.pack(side=tk.LEFT, expand=True)
            tk.Label(col, textvariable=var, bg=PANEL, fg=color,
                     font=("Segoe UI", 22, "bold")).pack()
            tk.Label(col, text=label_text, bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 8)).pack()

        card("Health Checks", self.stat_checks,   ACCENT)
        card("Crashes",        self.stat_crashes,  RED)
        card("Restarts",       self.stat_restarts, GREEN)

    # -- Log panel ---------------------------------------------------------------

    def _build_log_panel(self, parent):
        """Scrollable log viewer with per-event colour coding."""
        hdr = self._section_header(parent, "LIVE LOG")

        # Controls inside the header bar
        self.autoscroll = tk.BooleanVar(value=True)
        tk.Checkbutton(hdr, text="Auto-scroll", variable=self.autoscroll,
                       bg=HEADER_BG, fg=MUTED, selectcolor=BG,
                       activebackground=HEADER_BG, activeforeground=TEXT,
                       font=("Segoe UI", 8)).pack(side=tk.RIGHT, padx=6)
        self._btn(hdr, "Clear", self._clear_log,
                  bg=HEADER_BG, fg=MUTED).pack(side=tk.RIGHT, padx=4)

        self.log_text = scrolledtext.ScrolledText(
            parent,
            bg="#0d1117", fg=TEXT,
            font=("Consolas", 8),
            state=tk.DISABLED,
            wrap=tk.NONE,
            relief=tk.FLAT, borderwidth=0,
            padx=8, pady=6,
            selectbackground=ACCENT,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # Colour tags applied per log line based on [TAG] keywords
        self.log_text.tag_config("START",   foreground=GREEN)
        self.log_text.tag_config("RESTART", foreground=YELLOW)
        self.log_text.tag_config("DOWN",    foreground=RED)
        self.log_text.tag_config("ERROR",   foreground=RED,
                                 font=("Consolas", 8, "bold"))
        self.log_text.tag_config("CYCLE",   foreground=ACCENT)
        self.log_text.tag_config("CHECK",   foreground=MUTED)
        self.log_text.tag_config("DEFAULT", foreground=TEXT)

    # -- Status bar --------------------------------------------------------------

    def _build_statusbar(self):
        bar = tk.Frame(self.root, bg=HEADER_BG, height=24)
        bar.pack(fill=tk.X, side=tk.BOTTOM)
        bar.pack_propagate(False)

        self.status_var = tk.StringVar(
            value="Healer is not running.  Press 'Start Healer' to begin."
        )
        tk.Label(bar, textvariable=self.status_var,
                 bg=HEADER_BG, fg=MUTED,
                 font=("Segoe UI", 8), anchor="w").pack(side=tk.LEFT, padx=10)

        self.clock_var = tk.StringVar(value="")
        tk.Label(bar, textvariable=self.clock_var,
                 bg=HEADER_BG, fg=MUTED,
                 font=("Segoe UI", 8)).pack(side=tk.RIGHT, padx=10)

    # ──────────────────────────────────────────────────────────────────────────
    # Monitoring Logic  (runs in a daemon background thread)
    # ──────────────────────────────────────────────────────────────────────────

    def _launch_service(self, svc_cfg: dict):
        """
        Start a service script as a child process.
        Returns the Popen object, or None if the script path is invalid.

        sys.executable: uses the same Python that launched app.py.
        CREATE_NO_WINDOW: no extra console window per service on Windows.
        cwd=BASE_DIR: ensures relative paths inside service scripts resolve correctly.
        """
        script = os.path.join(BASE_DIR, svc_cfg["script"])
        if not os.path.exists(script):
            self.logger.error(f"[CONFIG] Script not found: {script}")
            return None

        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc  = subprocess.Popen(
            [sys.executable, script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=flags,
            cwd=BASE_DIR
        )
        self.logger.info(
            f"[START] {svc_cfg['name']} | PID={proc.pid} | "
            f"Script={svc_cfg['script']}"
        )
        return proc

    def _proc_alive(self, proc) -> bool:
        """
        True if the child process is still running.
        process.poll() returns None while alive; any integer = exited.
        psutil double-checks that the PID is still registered in the OS.
        """
        if proc is None:
            return False
        if proc.poll() is not None:
            return False
        try:
            return psutil.pid_exists(proc.pid)
        except Exception:
            return True

    def _monitoring_loop(self):
        """
        Core health-check loop -- runs in a daemon thread.

        1. Starts all services.
        2. Every check_interval seconds, calls _proc_alive() on each process.
        3. On failure: logs [DOWN], waits 1 s, restarts, logs [RESTART].
        4. Updates self.registry (protected by self.lock) for the UI to read.
        """
        self.logger.info("=" * 60)
        self.logger.info("[APP] Self-Healer STARTED via GUI (app.py)")
        self.logger.info(
            f"Managing {len(self.services)} services | "
            f"Check interval: {self.check_interval}s"
        )
        self.logger.info("=" * 60)

        # Initial launch of every configured service
        for svc in self.services:
            proc = self._launch_service(svc)
            with self.lock:
                self.registry[svc["name"]] = {
                    "process":       proc,
                    "script":        svc["script"],
                    "restart_count": 0,
                    "start_time":    datetime.now() if proc else None,
                    "status":        "RUNNING" if proc else "DOWN",
                }
            time.sleep(0.5)   # stagger starts to reduce burst I/O

        # Main loop
        while self.is_healing:
            for svc in self.services:
                if not self.is_healing:
                    break
                name = svc["name"]
                with self.lock:
                    info = dict(self.registry.get(name, {}))
                proc = info.get("process")

                # ---- Healthy ---------------------------------------------------
                if self._proc_alive(proc):
                    self.logger.debug(
                        f"[CHECK] {name} | STATUS=RUNNING | PID={proc.pid}")
                    with self.lock:
                        self.registry[name]["status"] = "RUNNING"

                # ---- Failure detected ------------------------------------------
                else:
                    old_pid   = proc.pid if proc else "N/A"
                    exit_code = proc.poll() if proc else "N/A"
                    self.logger.warning(
                        f"[DOWN] {name} | STATUS=CRASHED | "
                        f"PID={old_pid} | ExitCode={exit_code}"
                    )
                    with self.lock:
                        self.registry[name]["status"] = "RESTARTING"
                        self.total_crashes += 1

                    time.sleep(1)   # brief pause before restart (mirrors K8s backoff)

                    if not self.is_healing:
                        break

                    # Auto-restart
                    new_proc = self._launch_service(svc)
                    with self.lock:
                        if new_proc:
                            self.registry[name]["process"]       = new_proc
                            self.registry[name]["restart_count"] += 1
                            self.registry[name]["start_time"]    = datetime.now()
                            self.registry[name]["status"]        = "RUNNING"
                            self.total_restarts += 1
                            self.logger.info(
                                f"[RESTART] {name} | STATUS=RESTARTED | "
                                f"NewPID={new_proc.pid} | "
                                f"RestartCount={self.registry[name]['restart_count']}"
                            )
                        else:
                            self.registry[name]["status"] = "DOWN"
                            self.logger.error(
                                f"[ERROR] {name} | Failed to restart"
                            )

            with self.lock:
                self.cycle_count += 1

            self.logger.info(
                f"[CYCLE] #{self.cycle_count} complete | "
                f"Next check in {self.check_interval}s"
            )

            # Sleep in 0.5 s slices so stopping is responsive
            for _ in range(self.check_interval * 2):
                if not self.is_healing:
                    break
                time.sleep(0.5)

        self.logger.info("[APP] Self-Healer STOPPED")

    # ──────────────────────────────────────────────────────────────────────────
    # Button Actions
    # ──────────────────────────────────────────────────────────────────────────

    def _start_healing(self):
        """Start the monitoring thread."""
        if self.is_healing:
            return
        self.is_healing      = True
        self.cycle_count     = 0
        self.total_crashes   = 0
        self.total_restarts  = 0
        threading.Thread(target=self._monitoring_loop, daemon=True).start()

        self.btn_start.config(state=tk.DISABLED)
        self.btn_stop.config(state=tk.NORMAL)
        self.badge_var.set("  RUNNING  ")
        self.badge_lbl.config(bg="#1a7f37", fg="white")
        self.status_var.set(
            "Self-Healer is RUNNING.  All services are being monitored.")

    def _stop_healing(self):
        """Stop the monitor thread and terminate all child processes."""
        if not self.is_healing:
            return
        self.is_healing = False

        with self.lock:
            for name, info in self.registry.items():
                proc = info.get("process")
                if proc and proc.poll() is None:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                self.registry[name]["status"] = "STOPPED"

        self.btn_start.config(state=tk.NORMAL)
        self.btn_stop.config(state=tk.DISABLED)
        self.badge_var.set("  IDLE  ")
        self.badge_lbl.config(bg=BORDER, fg=MUTED)
        self.status_var.set(
            "Self-Healer STOPPED.  All services have been terminated.")

    def _kill_service(self, name: str):
        """
        Forcefully terminate one service for the viva demo.
        The monitor thread detects the crash within one check cycle
        and restarts it automatically -- demonstrating self-healing live.
        """
        with self.lock:
            proc = self.registry.get(name, {}).get("process")

        if proc and proc.poll() is None:
            try:
                proc.terminate()
                ts  = datetime.now().strftime("%H:%M:%S")
                msg = (f"{ts} | DEMO     | [DEMO] '{name}' manually killed"
                       f" -- watch auto-recovery!\n")
                self._write_to_log(msg, "RESTART")
            except Exception as exc:
                messagebox.showerror("Kill Failed", str(exc))
        else:
            messagebox.showinfo("Not Running",
                                f"'{name}' is not currently running.")

    def _generate_report(self):
        """Run dashboard.py to build the HTML report file."""
        dash = os.path.join(BASE_DIR, "dashboard.py")
        if not os.path.exists(dash):
            messagebox.showerror("Not Found", f"dashboard.py not found:\n{dash}")
            return
        try:
            result = subprocess.run(
                [sys.executable, dash],
                capture_output=True, text=True,
                cwd=BASE_DIR, timeout=20
            )
            if result.returncode == 0:
                messagebox.showinfo(
                    "Report Generated",
                    "HTML report saved to:\n  reports/report.html\n\n"
                    "Click 'Open in Browser' to view it."
                )
            else:
                messagebox.showerror("Dashboard Error",
                                     result.stderr[:600] or "Unknown error")
        except subprocess.TimeoutExpired:
            messagebox.showerror("Timeout", "dashboard.py took too long.")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def _open_report(self):
        """Open reports/report.html in the system default browser."""
        rel  = self.config.get("report_file", "reports/report.html")
        path = os.path.join(BASE_DIR, rel)
        if not os.path.exists(path):
            messagebox.showwarning("No Report",
                                   "report.html not found.\n"
                                   "Run 'Generate Report' first.")
            return
        webbrowser.open("file:///" + path.replace("\\", "/"))

    def _clear_log(self):
        """Clear the log viewer (does NOT delete healing_log.txt)."""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.config(state=tk.DISABLED)

    # ──────────────────────────────────────────────────────────────────────────
    # Log Tailer  (daemon thread + tkinter-safe writer)
    # ──────────────────────────────────────────────────────────────────────────

    def _start_log_tailer(self):
        """
        Seek to the current end of the log file so old entries are skipped,
        then launch the tailer thread.
        """
        if os.path.exists(self.log_path):
            with open(self.log_path, "r",
                      encoding="utf-8", errors="replace") as fh:
                fh.seek(0, 2)
                self._log_file_pos = fh.tell()
        threading.Thread(target=self._tail_log, daemon=True).start()

    def _tail_log(self):
        """
        Polls healing_log.txt every 0.5 s for new bytes.
        Posts new content to the main thread via root.after()
        because tkinter widgets must only be modified from the main thread.
        """
        while True:
            try:
                if os.path.exists(self.log_path):
                    with open(self.log_path, "r",
                              encoding="utf-8", errors="replace") as fh:
                        fh.seek(self._log_file_pos)
                        chunk = fh.read()
                        if chunk:
                            self._log_file_pos = fh.tell()
                            self.root.after(0, self._append_log_chunk, chunk)
            except Exception:
                pass
            time.sleep(0.5)

    def _append_log_chunk(self, text: str):
        """
        Insert new log lines into the ScrolledText widget with colour tags.
        Must be called on the main thread.
        """
        self.log_text.config(state=tk.NORMAL)
        for line in text.splitlines():
            if not line.strip():
                continue
            if   "[START]"   in line: tag = "START"
            elif "[RESTART]" in line: tag = "RESTART"
            elif "[DOWN]"    in line: tag = "DOWN"
            elif "[ERROR]"   in line: tag = "ERROR"
            elif "[CYCLE]"   in line: tag = "CYCLE"
            elif "[CHECK]"   in line: tag = "CHECK"
            else:                     tag = "DEFAULT"
            self.log_text.insert(tk.END, line + "\n", tag)
        if self.autoscroll.get():
            self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def _write_to_log(self, text: str, tag: str = "DEFAULT"):
        """Insert a single message directly into the log widget."""
        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, text, tag)
        if self.autoscroll.get():
            self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    # ──────────────────────────────────────────────────────────────────────────
    # Periodic UI Refresh  (1 second, runs on main tkinter thread)
    # ──────────────────────────────────────────────────────────────────────────

    def _refresh_ui(self):
        """
        Read a snapshot of the registry (thread-safe copy under lock),
        then update every widget without holding the lock.

        Scheduled to repeat every 1000 ms via root.after().
        """
        with self.lock:
            reg  = {k: dict(v) for k, v in self.registry.items()}
            chk  = self.cycle_count * max(len(self.services), 1)
            crsh = self.total_crashes
            rst  = self.total_restarts
            cyc  = self.cycle_count

        # Update each service row
        for name, info in reg.items():
            if name not in self.svc_widgets:
                continue
            w      = self.svc_widgets[name]
            status = info.get("status", "IDLE")
            proc   = info.get("process")

            if status == "RUNNING":
                dot_color = GREEN;  label_color = GREEN
                w["kill_btn"].config(
                    state=tk.NORMAL if self.is_healing else tk.DISABLED)
            elif status in ("DOWN", "STOPPED"):
                dot_color = RED;    label_color = RED
                w["kill_btn"].config(state=tk.DISABLED)
            elif status == "RESTARTING":
                dot_color = YELLOW; label_color = YELLOW
                w["kill_btn"].config(state=tk.DISABLED)
            else:
                dot_color = MUTED;  label_color = MUTED
                w["kill_btn"].config(state=tk.DISABLED)

            w["canvas"].itemconfig(w["dot"], fill=dot_color)
            w["status_var"].set(status)
            w["status_lbl"].config(fg=label_color)

            pid_str = str(proc.pid) if (proc and status == "RUNNING") else "---"
            w["pid_var"].set(f"PID: {pid_str}")
            w["restart_var"].set(f"Restarts: {info.get('restart_count', 0)}")

        # Update stats cards
        self.stat_checks.set(str(chk))
        self.stat_crashes.set(str(crsh))
        self.stat_restarts.set(str(rst))
        self.cycle_var.set(f"Cycle: {cyc}")

        # Update clock
        self.clock_var.set(datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))

        # Schedule next refresh
        self.root.after(1000, self._refresh_ui)

    # ──────────────────────────────────────────────────────────────────────────
    # Graceful Shutdown
    # ──────────────────────────────────────────────────────────────────────────

    def _on_close(self):
        """Called when the user clicks the window X button."""
        if self.is_healing:
            if not messagebox.askyesno(
                "Quit",
                "The Self-Healer is running.\n\n"
                "Stop all services and close?"
            ):
                return
            self._stop_healing()
        self.root.destroy()


# ── Entry Point ───────────────────────────────────────────────────────────────

def main():
    """Launch the GUI application."""
    root = tk.Tk()
    SmartCityApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
