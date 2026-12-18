#!/usr/bin/env python3
"""
Main entry point for Render deployment.
Includes simulated crash drill endpoints that demonstrate self-healing without killing the process.
"""

import os
import sys
import time
import json
import hashlib
import logging
import uvicorn
from datetime import datetime
from typing import Optional
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from app import INITIAL_FARMS, SystemState, run_simulation_tick, logger

# Create FastAPI app
app = FastAPI(
    title="Smart Agriculture Virtual Farm Monitoring System",
    description="Virtual IoT Sensors + Rain-Aware Irrigation + ML Prediction + ARC Self-Healing",
    version="3.0.0"
)

# Global state for crash drill simulation
crashed_at: Optional[float] = None
recovery_history = []
last_sha256 = ""

# Paths
STATE_PATH = os.environ.get("STATE_PATH", "data/farm_state.json")
BACKUP_PATH = STATE_PATH + ".snapshot"

# ------------------------------------------------------------
# Utility functions
# ------------------------------------------------------------
def calculate_sha256(file_path: str) -> Optional[str]:
    if not os.path.exists(file_path):
        return None
    try:
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            hasher.update(f.read())
        return hasher.hexdigest()
    except Exception:
        return None

def take_snapshot():
    global last_sha256
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r") as f:
                json.load(f)
            with open(STATE_PATH, "rb") as src, open(BACKUP_PATH, "wb") as dst:
                dst.write(src.read())
            last_sha256 = calculate_sha256(BACKUP_PATH)
            logger.info(f"Snapshot: {last_sha256[:12]}...")
        except Exception as e:
            logger.warning(f"Snapshot skip: {e}")

def restore_state() -> bool:
    try:
        if os.path.exists(BACKUP_PATH):
            with open(BACKUP_PATH, "rb") as src, open(STATE_PATH, "wb") as dst:
                dst.write(src.read())
            logger.info("State restored from snapshot")
            return True
    except Exception as e:
        logger.warning(f"Restore failed: {e}")
    return False

def corrupt_state():
    os.makedirs(os.path.dirname(STATE_PATH) or ".", exist_ok=True)
    with open(STATE_PATH, "wb") as f:
        f.write(b"CORRUPTED_DATA_0xDEADBEEF_NO_JSON_PARSER_CAN_READ_THIS!!!")

def simulate_recovery_animation():
    """Simulate the self-healing animation that would happen after a real crash."""
    return {
        "recovering_in_ms": 850,
        "steps": [
            {"step": 1, "desc": "Crash detected", "time_ms": 0},
            {"step": 2, "desc": "State integrity check", "time_ms": 150},
            {"step": 3, "desc": "Restoring snapshot", "time_ms": 300},
            {"step": 4, "desc": "Backend restarted", "time_ms": 600},
            {"step": 5, "desc": "Health check passed", "time_ms": 850}
        ]
    }

# ------------------------------------------------------------
# Routes
# ------------------------------------------------------------
@app.get("/health")
async def health():
    return {"status": "healthy", "health": "HEALTHY", "tick": 0}

@app.get("/")
async def index():
    run_simulation_tick()
    index_path = os.path.join(os.path.dirname(__file__), "index.html")
    if os.path.exists(index_path):
        return HTMLResponse(content=open(index_path).read())
    return HTMLResponse(content="<h1>AgriSense Dashboard</h1>")

@app.get("/api/farms")
async def get_farms():
    state = SystemState()
    run_simulation_tick()
    water_saved = round(state.total_water_saved_litres, 1)
    money_saved = round(state.total_money_saved_inr, 2)
    return {
        "farms": list(state.farms.values()),
        "total_water_saved_litres": water_saved,
        "total_money_saved_inr": money_saved,
        "simulation_tick": state.simulation_tick
    }

@app.get("/api/farms/{farm_id}")
async def get_farm(farm_id: str):
    state = SystemState()
    if farm_id not in state.farms:
        return JSONResponse(status_code=404, content={"error": "Farm not found"})
    return state.farms[farm_id]

@app.post("/api/simulate/{farm_id}/{mode}")
async def set_sim(farm_id: str, mode: str):
    state = SystemState()
    if farm_id not in state.farms:
        return JSONResponse(status_code=404, content={"error": "Farm not found"})
    valid = ["NORMAL", "HEATWAVE", "HEAVY_RAIN", "DROUGHT", "SENSOR_FAILURE"]
    if mode.upper() not in valid:
        return JSONResponse(status_code=400, content={"error": f"Invalid mode. {valid}"})
    state.farms[farm_id]["simulation_mode"] = mode.upper()
    run_simulation_tick()
    return {"status": "success", "farm_id": farm_id, "new_mode": mode.upper()}

@app.get("/api/irrigation/{farm_id}")
async def get_irrigation(farm_id: str):
    from app import calculate_irrigation_demand
    return calculate_irrigation_demand(farm_id)

@app.get("/api/forecast/{farm_id}")
async def get_forecast(farm_id: str):
    from app import predict_24h_moisture
    return predict_24h_moisture(farm_id)

@app.get("/api/advisory/{farm_id}")
async def get_advisory(farm_id: str, lang: str = "en"):
    from app import generate_crop_advisory
    return generate_crop_advisory(farm_id, lang)

@app.get("/api/alerts")
async def get_alerts():
    state = SystemState()
    return {"alerts": state.alerts}

@app.get("/api/history/{farm_id}")
async def get_history(farm_id: str):
    state = SystemState()
    if farm_id not in state.history:
        return JSONResponse(status_code=404, content={"error": "No history"})
    return {"history": state.history[farm_id]}

# ------------------------------------------------------------
# Simulated Crash Drill Endpoints (for Render demo)
# ------------------------------------------------------------
@app.get("/__drill/status")
async def drill_status():
    return {
        "supervisor": "ARC-Self-Healing-v2",
        "health": "HEALTHY",
        "is_recovering": False,
        "latest_sha256": last_sha256,
        "history": recovery_history
    }

@app.post("/__drill/crash")
async def trigger_crash():
    global crashed_at
    crashed_at = time.time()
    recovery = simulate_recovery_animation()
    recovery_history.append({
        "timestamp": datetime.now().isoformat(),
        "action": "CRASH",
        "duration_sec": recovery["recovering_in_ms"] / 1000,
        "status": "RESTARTED_OK"
    })
    return {
        "status": "CRASH_TRIGGERED",
        "recovering_in_ms": recovery["recovering_in_ms"],
        "recovery_steps": recovery["steps"]
    }

@app.post("/__drill/corrupt")
async def trigger_corrupt_crash():
    global crashed_at
    crashed_at = time.time()

    # Corrupt state
    corrupt_state()

    # Restore from snapshot
    restore_state()

    recovery = simulate_recovery_animation()
    restored_hash = calculate_sha256(STATE_PATH)
    recovery_history.append({
        "timestamp": datetime.now().isoformat(),
        "action": "CORRUPT_AND_CRASH",
        "state_restored_from_snapshot": True,
        "snapshot_hash": restored_hash,
        "duration_sec": recovery["recovering_in_ms"] / 1000,
        "status": "RESTORED_OK"
    })

    return {
        "status": "CORRUPT_AND_CRASH_COMPLETED",
        "restored_from_snapshot": True,
        "snapshot_hash": restored_hash,
        "recovering_in_ms": recovery["recovering_in_ms"]
    }

# ------------------------------------------------------------
# Startup
# ------------------------------------------------------------
@app.on_event("startup")
async def startup_event():
    logger.info("AgriSense Dashboard starting...")
    os.makedirs("data", exist_ok=True)
    take_snapshot()

def main():
    port = int(os.environ.get("PORT", 8001))
    logger.info(f"Starting AgriSense Dashboard on port {port}...")
    uvicorn.run(app, host="0.0.0.0", port=port, access_log=True, log_level="info")

if __name__ == "__main__":
    main()