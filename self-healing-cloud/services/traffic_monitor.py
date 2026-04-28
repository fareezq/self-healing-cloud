"""
Traffic Monitor Service
=======================
Simulates a real-time traffic monitoring service for a Smart City.

In a real Smart City, this service would connect to IoT roadside sensors,
CCTV cameras, and GPS data streams to measure vehicle counts, speeds, and
congestion at each intersection.

Here we simulate those sensor readings with random data to demonstrate
how a long-running microservice behaves — and how the self-healer detects
and recovers from its failure.

Author : Smart City Project — BCA Final Year
"""

import time
import logging
import random
import os
import sys

# Ensure Unicode characters display correctly in Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ──────────────────────────────────────────────────────────────
# Directory Setup
# os.path.dirname(__file__)  → folder where THIS script lives (services/)
# os.path.dirname(...)       → one level up → project root
# We store logs in <project_root>/logs/
# ──────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR  = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)  # Create logs/ if it doesn't already exist

LOG_FILE = os.path.join(LOG_DIR, "traffic_monitor.log")

# ──────────────────────────────────────────────────────────────
# Logging Configuration
# We write to both the log FILE and the terminal (stdout) so the
# self_healer's subprocess pipe can capture output if needed.
# ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [TRAFFIC MONITOR] %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("TrafficMonitor")

# ──────────────────────────────────────────────────────────────
# Simulated Smart City Data
# These represent real intersections / routes in a typical city.
# ──────────────────────────────────────────────────────────────
INTERSECTIONS = [
    "MG Road & 1st Cross",
    "Main Bazaar & Central Avenue",
    "Railway Station Junction",
    "City Mall Roundabout",
    "Tech Park Gate-1",
]

TRAFFIC_LEVELS = {
    "LOW":       (0.30, range(5,   80)),   # weight, vehicle-count range
    "MODERATE":  (0.40, range(80,  180)),
    "HIGH":      (0.20, range(180, 300)),
    "CONGESTED": (0.10, range(300, 500)),
}


def get_traffic_reading(intersection: str) -> dict:
    """
    Simulate a single traffic sensor reading for one intersection.

    Returns a dict with: level, vehicle_count, avg_speed_kmph, signal_timing_s.
    Random weights make LOW/MODERATE more likely than CONGESTED (realistic).
    """
    level    = random.choices(
        list(TRAFFIC_LEVELS.keys()),
        weights=[v[0] for v in TRAFFIC_LEVELS.values()]
    )[0]
    vehicles = random.choice(list(TRAFFIC_LEVELS[level][1]))

    # Speed inversely proportional to congestion
    speed_map = {"LOW": (50, 80), "MODERATE": (30, 50), "HIGH": (15, 30), "CONGESTED": (5, 15)}
    avg_speed = random.randint(*speed_map[level])

    # Signal green-time in seconds (longer when congested → try to clear queue)
    signal    = random.randint(30, 90)

    return {
        "intersection":   intersection,
        "level":          level,
        "vehicles":       vehicles,
        "avg_speed_kmph": avg_speed,
        "signal_timing_s": signal,
    }


def monitor_traffic():
    """
    Main service loop — runs indefinitely, polling every few seconds.

    Each cycle logs traffic readings for every intersection.
    The self_healer monitors whether this process is alive; if this
    function ever exits unexpectedly the healer will restart the script.
    """
    logger.info("=" * 60)
    logger.info("Traffic Monitor Service STARTED — Smart City Grid Online")
    logger.info(f"Monitoring {len(INTERSECTIONS)} intersections.")
    logger.info("=" * 60)

    cycle = 1  # Track how many monitoring cycles have run since start

    while True:
        logger.info(f"--- Monitoring Cycle #{cycle} ---")

        for intersection in INTERSECTIONS:
            data = get_traffic_reading(intersection)
            logger.info(
                f"[{data['level']:>9}] {data['intersection']:<35} | "
                f"Vehicles: {data['vehicles']:>3} | "
                f"Avg Speed: {data['avg_speed_kmph']:>2} km/h | "
                f"Signal: {data['signal_timing_s']}s"
            )

        cycle += 1
        # Poll every 5–8 seconds to simulate realistic sensor intervals
        time.sleep(random.uniform(5, 8))


# ──────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    try:
        monitor_traffic()
    except KeyboardInterrupt:
        logger.info("Traffic Monitor Service stopped by user (KeyboardInterrupt).")
    except Exception as exc:
        # Log the crash before dying so we have a trail in the log file
        logger.critical(f"Traffic Monitor crashed unexpectedly: {exc}", exc_info=True)
        sys.exit(1)  # Non-zero exit → self_healer knows it crashed
