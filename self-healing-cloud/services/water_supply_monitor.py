"""
Water Supply Monitor Service
=============================
Simulates a real-time water supply monitoring service for a Smart City.

In production, this service would interface with SCADA (Supervisory Control
and Data Acquisition) systems that read water pressure gauges, flow meters,
and reservoir level sensors across the city's distribution network.

If this service crashes (simulated or real), the self-healer detects it within
one check interval and automatically restarts it — ensuring continuous monitoring
of a critical public utility.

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
# Directory Setup -- same pattern as other services
# ──────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR  = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "water_supply_monitor.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [WATER SUPPLY MONITOR] %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("WaterSupplyMonitor")

# ──────────────────────────────────────────────────────────────
# Simulated Infrastructure Data
# ──────────────────────────────────────────────────────────────
ZONES = [
    {"name": "Zone A — Residential North",  "demand_l_min": (800,  1200)},
    {"name": "Zone B — Commercial Central", "demand_l_min": (1200, 2000)},
    {"name": "Zone C — Industrial West",    "demand_l_min": (2000, 4000)},
    {"name": "Zone D — Residential South",  "demand_l_min": (600,  1000)},
    {"name": "Zone E — Hospital District",  "demand_l_min": (400,   700)},
]

RESERVOIRS = [
    {"name": "Main Reservoir",  "capacity_ML": 50},
    {"name": "South Tank",      "capacity_ML": 20},
    {"name": "Elevated Tank-1", "capacity_ML":  5},
]


def get_zone_reading(zone: dict) -> dict:
    """
    Simulate one sensor reading for a distribution zone.

    Returns pressure (bar), flow rate (L/min), and a quality flag.
    Pressure < 1.5 bar indicates a possible leak or pump failure.
    """
    demand_min, demand_max = zone["demand_l_min"]
    flow_rate  = random.randint(demand_min, demand_max)

    # Normal pressure range 2.0–5.0 bar; occasional drop to simulate stress
    pressure   = round(random.uniform(1.2, 5.5), 2)
    quality_ok = random.random() > 0.05     # 95% of readings show clean water

    alert = None
    if pressure < 1.5:
        alert = "LOW PRESSURE — possible pipe burst or pump failure"
    elif pressure > 5.0:
        alert = "HIGH PRESSURE — risk of pipe damage"
    elif not quality_ok:
        alert = "QUALITY ALERT — turbidity threshold exceeded"

    return {
        "zone":        zone["name"],
        "flow_rate":   flow_rate,
        "pressure_bar": pressure,
        "quality_ok":  quality_ok,
        "alert":       alert,
    }


def get_reservoir_level(reservoir: dict) -> dict:
    """
    Simulate the current water level of a reservoir.

    Returns percentage full and status (NORMAL / LOW / CRITICAL).
    """
    pct = round(random.uniform(20.0, 98.0), 1)
    if pct < 30:
        status = "CRITICAL"
    elif pct < 50:
        status = "LOW"
    else:
        status = "NORMAL"
    return {"name": reservoir["name"], "level_pct": pct, "status": status}


def monitor_water_supply():
    """
    Main service loop for the Water Supply Monitor.

    Polls each distribution zone and reservoir, logs readings, and
    flags any anomalies.  Designed to run indefinitely as a service.
    """
    logger.info("=" * 60)
    logger.info("Water Supply Monitor Service STARTED — City SCADA Online")
    logger.info(f"Monitoring {len(ZONES)} zones and {len(RESERVOIRS)} reservoirs.")
    logger.info("=" * 60)

    cycle = 1

    while True:
        logger.info(f"--- Monitoring Cycle #{cycle} ---")

        # 1. Check each distribution zone
        for zone in ZONES:
            reading = get_zone_reading(zone)
            level_str = f"Press: {reading['pressure_bar']} bar | Flow: {reading['flow_rate']} L/min"
            quality   = "OK" if reading["quality_ok"] else "ALERT"

            if reading["alert"]:
                # Use WARNING so it stands out in the log for viva demonstration
                logger.warning(
                    f"[ALERT] {reading['zone']:<35} | {level_str} | "
                    f"Quality: {quality} | {reading['alert']}"
                )
            else:
                logger.info(
                    f"[OK]    {reading['zone']:<35} | {level_str} | "
                    f"Quality: {quality}"
                )

        # 2. Check reservoir levels
        for reservoir in RESERVOIRS:
            lvl = get_reservoir_level(reservoir)
            log_fn = logger.warning if lvl["status"] != "NORMAL" else logger.info
            log_fn(
                f"[RESERVOIR] {lvl['name']:<20} | Level: {lvl['level_pct']:>5}% | "
                f"Status: {lvl['status']}"
            )

        cycle += 1
        time.sleep(random.uniform(5, 8))


# ──────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    try:
        monitor_water_supply()
    except KeyboardInterrupt:
        logger.info("Water Supply Monitor stopped by user (KeyboardInterrupt).")
    except Exception as exc:
        logger.critical(f"Water Supply Monitor crashed: {exc}", exc_info=True)
        sys.exit(1)
