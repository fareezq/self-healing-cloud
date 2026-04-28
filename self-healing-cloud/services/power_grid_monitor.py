"""
Power Grid Monitor Service
==========================
Simulates a real-time power grid monitoring service for a Smart City.

In a real deployment this would read from smart meters, substation SCADA
terminals, and RTUs (Remote Terminal Units) across the city's electricity
distribution network.  Data points include load (kW), voltage (V),
frequency (Hz), and transformer health.

Power grid monitoring is safety-critical — any downtime in the monitoring
service could mean delayed response to an outage.  The self-healer ensures
this process is automatically restarted within seconds of failure.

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
# ──────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR  = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "power_grid_monitor.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [POWER GRID MONITOR] %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("PowerGridMonitor")

# ──────────────────────────────────────────────────────────────
# Simulated Grid Infrastructure
# ──────────────────────────────────────────────────────────────
SUBSTATIONS = [
    {"name": "Substation Alpha — North Grid",   "capacity_kw": 5000},
    {"name": "Substation Beta  — South Grid",   "capacity_kw": 4500},
    {"name": "Substation Gamma — Industrial",   "capacity_kw": 8000},
    {"name": "Substation Delta — Hospital/EDU", "capacity_kw": 2000},
]

RENEWABLE_SOURCES = [
    "Solar Farm A (Outskirts)",
    "Wind Farm B (Hilltop)",
    "Rooftop Solar (Residential)",
]

# Ideal grid frequency is 50 Hz (India); tolerance ±0.5 Hz
NOMINAL_FREQUENCY_HZ = 50.0
NOMINAL_VOLTAGE_V    = 230.0


def get_substation_reading(substation: dict) -> dict:
    """
    Simulate one telemetry snapshot from a substation.

    Returns current load, voltage, frequency, and any fault flags.
    Load > 90% of capacity triggers a HIGH-LOAD warning.
    """
    capacity = substation["capacity_kw"]
    load_pct  = random.uniform(40, 105)        # Sometimes over-capacity (fault sim)
    load_kw   = round(capacity * load_pct / 100, 1)
    voltage   = round(random.gauss(NOMINAL_VOLTAGE_V, 8), 1)   # ±8 V std deviation
    frequency = round(random.gauss(NOMINAL_FREQUENCY_HZ, 0.3), 2)

    faults = []
    if load_pct > 90:
        faults.append(f"HIGH LOAD ({load_pct:.1f}% capacity)")
    if voltage < 207 or voltage > 253:          # ±10% of 230 V
        faults.append(f"VOLTAGE OUT OF RANGE ({voltage} V)")
    if abs(frequency - NOMINAL_FREQUENCY_HZ) > 0.5:
        faults.append(f"FREQUENCY DEVIATION ({frequency} Hz)")

    return {
        "name":      substation["name"],
        "load_kw":   load_kw,
        "load_pct":  round(load_pct, 1),
        "voltage_v": voltage,
        "freq_hz":   frequency,
        "faults":    faults,
    }


def get_renewable_output() -> list:
    """
    Simulate the current power output from renewable energy sources.

    Returns a list of dicts with source name and output in kW.
    Output varies based on simulated weather conditions.
    """
    weather_factor = random.uniform(0.3, 1.0)   # Cloud cover / wind speed proxy
    readings = []
    for src in RENEWABLE_SOURCES:
        max_kw  = random.randint(200, 800)
        out_kw  = round(max_kw * weather_factor, 1)
        readings.append({"source": src, "output_kw": out_kw,
                          "efficiency_pct": round(weather_factor * 100, 1)})
    return readings


def monitor_power_grid():
    """
    Main service loop for the Power Grid Monitor.

    Continuously checks substations and renewable sources, logs readings,
    and flags faults.  Designed to run indefinitely as a microservice.
    """
    logger.info("=" * 60)
    logger.info("Power Grid Monitor Service STARTED — Grid SCADA Online")
    logger.info(f"Monitoring {len(SUBSTATIONS)} substations, "
                f"{len(RENEWABLE_SOURCES)} renewable sources.")
    logger.info("=" * 60)

    cycle = 1

    while True:
        logger.info(f"--- Monitoring Cycle #{cycle} ---")

        # 1. Substation health sweep
        total_load = 0
        for sub in SUBSTATIONS:
            data = get_substation_reading(sub)
            total_load += data["load_kw"]

            base_msg = (
                f"{data['name']:<40} | "
                f"Load: {data['load_kw']:>7} kW ({data['load_pct']:>5}%) | "
                f"V: {data['voltage_v']:>5} V | "
                f"F: {data['freq_hz']} Hz"
            )

            if data["faults"]:
                for fault in data["faults"]:
                    logger.warning(f"[FAULT] {base_msg} | {fault}")
            else:
                logger.info(f"[OK]    {base_msg}")

        logger.info(f"[GRID TOTAL LOAD] {total_load:.1f} kW across all substations")

        # 2. Renewable energy snapshot
        for src_data in get_renewable_output():
            logger.info(
                f"[RENEWABLE] {src_data['source']:<35} | "
                f"Output: {src_data['output_kw']:>6} kW | "
                f"Efficiency: {src_data['efficiency_pct']}%"
            )

        cycle += 1
        time.sleep(random.uniform(5, 8))


# ──────────────────────────────────────────────────────────────
# Entry Point
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    try:
        monitor_power_grid()
    except KeyboardInterrupt:
        logger.info("Power Grid Monitor stopped by user (KeyboardInterrupt).")
    except Exception as exc:
        logger.critical(f"Power Grid Monitor crashed: {exc}", exc_info=True)
        sys.exit(1)
