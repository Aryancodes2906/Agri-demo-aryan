import os
import sys
import time
import math
import json
import random
import hashlib
import logging
import uvicorn
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SmartAgri")

app = FastAPI(
    title="Smart Agriculture & Virtual Farm Monitoring System",
    description="IoT Virtual Sensors, AI Anomaly Detection, Rain-Aware Smart Irrigation, 24h ML Prediction & ARC Self-Healing",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------------------------------------------------------
# Global Data & State Management
# -----------------------------------------------------------------------------
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
STATE_FILE = os.path.join(DATA_DIR, "farm_state.json")
HISTORY_FILE = os.path.join(DATA_DIR, "telemetry_history.json")
os.makedirs(DATA_DIR, exist_ok=True)

# Farm Definitions (5 Locations in Maharashtra)
INITIAL_FARMS = {
    "FARM-01": {
        "id": "FARM-01",
        "name": "Nashik Vineyard & Tomato Plot",
        "location": "Nashik",
        "lat": 20.0059,
        "lon": 73.7898,
        "crop": "Tomato",
        "area_acres": 2.5,
        "root_depth_m": 0.4,
        "ideal_moisture_min": 55.0,
        "ideal_moisture_max": 75.0,
        "ideal_temp_min": 20.0,
        "ideal_temp_max": 30.0,
        "soil_type": "Clay Loam",
        "current": {
            "soil_moisture": 52.4,
            "temperature": 27.8,
            "humidity": 62.0,
            "rainfall_mm": 0.0,
            "solar_radiation": 650.0,
            "sensor_status": "NORMAL",
            "last_updated": datetime.now().isoformat()
        },
        "simulation_mode": "NORMAL", # NORMAL, HEATWAVE, HEAVY_RAIN, DROUGHT, SENSOR_FAILURE
        "forecast_rain_6h_mm": 12.0
    },
    "FARM-02": {
        "id": "FARM-02",
        "name": "Pune Sugarcane Estate",
        "location": "Pune",
        "lat": 18.5204,
        "lon": 73.8567,
        "crop": "Sugarcane",
        "area_acres": 5.0,
        "root_depth_m": 0.8,
        "ideal_moisture_min": 65.0,
        "ideal_moisture_max": 85.0,
        "ideal_temp_min": 22.0,
        "ideal_temp_max": 35.0,
        "soil_type": "Black Soil (Regur)",
        "current": {
            "soil_moisture": 71.0,
            "temperature": 29.5,
            "humidity": 58.0,
            "rainfall_mm": 0.0,
            "solar_radiation": 720.0,
            "sensor_status": "NORMAL",
            "last_updated": datetime.now().isoformat()
        },
        "simulation_mode": "NORMAL",
        "forecast_rain_6h_mm": 0.0
    },
    "FARM-03": {
        "id": "FARM-03",
        "name": "Nagpur Cotton Field",
        "location": "Nagpur",
        "lat": 21.1458,
        "lon": 79.0882,
        "crop": "Cotton",
        "area_acres": 4.0,
        "root_depth_m": 0.6,
        "ideal_moisture_min": 50.0,
        "ideal_moisture_max": 70.0,
        "ideal_temp_min": 25.0,
        "ideal_temp_max": 35.0,
        "soil_type": "Deep Black Soil",
        "current": {
            "soil_moisture": 44.5,
            "temperature": 34.2,
            "humidity": 45.0,
            "rainfall_mm": 0.0,
            "solar_radiation": 810.0,
            "sensor_status": "NORMAL",
            "last_updated": datetime.now().isoformat()
        },
        "simulation_mode": "NORMAL",
        "forecast_rain_6h_mm": 2.0
    },
    "FARM-04": {
        "id": "FARM-04",
        "name": "Solapur Wheat Farm",
        "location": "Solapur",
        "lat": 17.6599,
        "lon": 75.9064,
        "crop": "Wheat",
        "area_acres": 3.0,
        "root_depth_m": 0.5,
        "ideal_moisture_min": 45.0,
        "ideal_moisture_max": 65.0,
        "ideal_temp_min": 15.0,
        "ideal_temp_max": 25.0,
        "soil_type": "Medium Black Soil",
        "current": {
            "soil_moisture": 48.0,
            "temperature": 23.5,
            "humidity": 55.0,
            "rainfall_mm": 0.0,
            "solar_radiation": 680.0,
            "sensor_status": "NORMAL",
            "last_updated": datetime.now().isoformat()
        },
        "simulation_mode": "NORMAL",
        "forecast_rain_6h_mm": 0.0
    },
    "FARM-05": {
        "id": "FARM-05",
        "name": "Kolhapur Paddy & Rice Field",
        "location": "Kolhapur",
        "lat": 16.7050,
        "lon": 74.2433,
        "crop": "Rice",
        "area_acres": 3.5,
        "root_depth_m": 0.3,
        "ideal_moisture_min": 70.0,
        "ideal_moisture_max": 90.0,
        "ideal_temp_min": 22.0,
        "ideal_temp_max": 32.0,
        "soil_type": "Alluvial Clay",
        "current": {
            "soil_moisture": 78.5,
            "temperature": 26.0,
            "humidity": 75.0,
            "rainfall_mm": 5.4,
            "solar_radiation": 590.0,
            "sensor_status": "NORMAL",
            "last_updated": datetime.now().isoformat()
        },
        "simulation_mode": "NORMAL",
        "forecast_rain_6h_mm": 18.0
    }
}

class SystemState:
    def __init__(self):
        self.farms: Dict[str, Any] = {}
        self.history: Dict[str, List[Dict[str, Any]]] = {}
        self.alerts: List[Dict[str, Any]] = []
        self.total_water_saved_litres: float = 48500.0
        self.total_money_saved_inr: float = 970.0
        self.simulation_tick: int = 0
        self.load_state()

    def load_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    data = json.load(f)
                    self.farms = data.get("farms", INITIAL_FARMS)
                    self.alerts = data.get("alerts", [])
                    self.total_water_saved_litres = data.get("total_water_saved_litres", 48500.0)
                    self.total_money_saved_inr = data.get("total_money_saved_inr", 970.0)
                    self.simulation_tick = data.get("simulation_tick", 0)
                    logger.info("Loaded state from JSON successfully.")
            except Exception as e:
                logger.error(f"Error parsing state file: {e}. Resetting to initial.")
                self.farms = INITIAL_FARMS
        else:
            self.farms = INITIAL_FARMS
            self.save_state()

        if os.path.exists(HISTORY_FILE):
            try:
                with open(HISTORY_FILE, "r") as f:
                    self.history = json.load(f)
            except Exception as e:
                self.history = {}

        # Ensure initial historical seed data if empty
        if not self.history:
            self.generate_initial_history()

    def save_state(self):
        data = {
            "farms": self.farms,
            "alerts": self.alerts[-50:], # keep last 50
            "total_water_saved_litres": self.total_water_saved_litres,
            "total_money_saved_inr": self.total_money_saved_inr,
            "simulation_tick": self.simulation_tick,
            "updated_at": datetime.now().isoformat()
        }
        with open(STATE_FILE, "w") as f:
            json.dump(data, f, indent=2)

        with open(HISTORY_FILE, "w") as f:
            json.dump(self.history, f, indent=2)

    def generate_initial_history(self):
        """Generate 24 hours of realistic past historical telemetry ticks (1 reading/hour)"""
        now = datetime.now()
        for farm_id, farm in self.farms.items():
            self.history[farm_id] = []
            base_moisture = farm["current"]["soil_moisture"]
            base_temp = farm["current"]["temperature"]

            for h in range(24, 0, -1):
                t_stamp = now - timedelta(hours=h)
                hour_of_day = t_stamp.hour

                # Diurnal curve: Temp peaks at 14:00 (2 PM), lowest at 04:00 (4 AM)
                temp_variation = math.sin((hour_of_day - 8) * math.pi / 12) * 5.0
                temp = round(base_temp + temp_variation + random.uniform(-0.5, 0.5), 1)

                # Humidity inversely related to temperature
                humidity = round(max(30, min(95, 80.0 - (temp - 20) * 2.5 + random.uniform(-2, 2))), 1)

                # Gradual moisture depletion
                depletion = (0.2 if 8 <= hour_of_day <= 18 else 0.05)
                base_moisture = max(20.0, base_moisture - depletion + random.uniform(-0.1, 0.1))

                self.history[farm_id].append({
                    "timestamp": t_stamp.isoformat(),
                    "soil_moisture": round(base_moisture, 1),
                    "temperature": temp,
                    "humidity": humidity,
                    "rainfall_mm": 0.0,
                    "solar_radiation": round(max(0, math.sin((hour_of_day - 6) * math.pi / 12) * 850), 1) if 6 <= hour_of_day <= 18 else 0.0
                })

state = SystemState()

# -----------------------------------------------------------------------------
# IoT Virtual Sensor Physics Simulation Engine
# -----------------------------------------------------------------------------
def run_simulation_tick():
    """Calculates updated virtual sensor physics per field based on time & simulation mode."""
    state.simulation_tick += 1
    now = datetime.now()
    hour = now.hour

    for farm_id, farm in state.farms.items():
        curr = farm["current"]
        mode = farm.get("simulation_mode", "NORMAL")

        # 1. Base Diurnal Temperature & Humidity
        diurnal_temp_offset = math.sin((hour - 8) * math.pi / 12) * 4.0
        base_temp = 26.0 + diurnal_temp_offset + random.uniform(-0.3, 0.3)
        base_humidity = max(35.0, min(90.0, 75.0 - (base_temp - 20.0) * 2.0 + random.uniform(-1.0, 1.0)))
        base_solar = max(0.0, math.sin((hour - 6) * math.pi / 12) * 850.0) if 6 <= hour <= 18 else 0.0

        # 2. Soil Evapotranspiration (ET0 approximation)
        # Higher temp + solar radiation = faster soil drying
        et0_rate = (0.0023 * (base_temp + 17.8) * math.sqrt(max(1.0, base_temp - 15.0))) * (0.15 if 6 <= hour <= 18 else 0.03)
        moisture_delta = -et0_rate
        rain_mm = 0.0

        # 3. Apply Simulation Mode Overlays
        if mode == "HEATWAVE":
            base_temp += random.uniform(8.0, 12.0)
            base_humidity = max(20.0, base_humidity - 25.0)
            moisture_delta -= 0.8 # Severe drying
            curr["sensor_status"] = "WARNING_HEATWAVE"
        elif mode == "HEAVY_RAIN":
            rain_mm = round(random.uniform(8.0, 25.0), 1)
            moisture_delta += rain_mm * 1.5 # Moisture spike
            base_temp -= 4.0
            base_humidity = min(98.0, base_humidity + 20.0)
            curr["sensor_status"] = "RAIN_ACTIVE"
        elif mode == "DROUGHT":
            base_temp += random.uniform(3.0, 6.0)
            moisture_delta -= 0.4
            farm["forecast_rain_6h_mm"] = 0.0
            curr["sensor_status"] = "WARNING_DROUGHT"
        elif mode == "SENSOR_FAILURE":
            curr["sensor_status"] = "FAULTY_SENSOR"
            # In sensor failure, sensor value freezes or reads noise, but system self-corrects using neighbors
            avg_neighbor_moisture = sum(f["current"]["soil_moisture"] for f_id, f in state.farms.items() if f_id != farm_id) / 4.0
            curr["soil_moisture"] = round(avg_neighbor_moisture + random.uniform(-1.0, 1.0), 1)
            curr["temperature"] = round(base_temp, 1)
            curr["humidity"] = round(base_humidity, 1)
            curr["last_updated"] = now.isoformat()
            continue # skip normal update
        else:
            curr["sensor_status"] = "NORMAL"

        # Apply new calculated moisture
        new_moisture = max(10.0, min(98.0, curr["soil_moisture"] + moisture_delta))
        curr["soil_moisture"] = round(new_moisture, 1)
        curr["temperature"] = round(base_temp, 1)
        curr["humidity"] = round(base_humidity, 1)
        curr["rainfall_mm"] = rain_mm
        curr["solar_radiation"] = round(base_solar, 1)
        curr["last_updated"] = now.isoformat()

        # Append to telemetry history
        if farm_id not in state.history:
            state.history[farm_id] = []
        state.history[farm_id].append({
            "timestamp": now.isoformat(),
            "soil_moisture": curr["soil_moisture"],
            "temperature": curr["temperature"],
            "humidity": curr["humidity"],
            "rainfall_mm": curr["rainfall_mm"],
            "solar_radiation": curr["solar_radiation"]
        })
        # Keep last 100 history items per farm
        if len(state.history[farm_id]) > 100:
            state.history[farm_id] = state.history[farm_id][-100:]

        # 4. Check & Trigger Anomaly Alerts
        check_anomalies_and_alerts(farm_id, farm)

    state.save_state()

def check_anomalies_and_alerts(farm_id: str, farm: Dict[str, Any]):
    curr = farm["current"]
    moisture = curr["soil_moisture"]
    temp = curr["temperature"]
    crop = farm["crop"]

    # Threshold checks
    if moisture < farm["ideal_moisture_min"]:
        add_alert(
            farm_id=farm_id,
            severity="HIGH" if moisture < (farm["ideal_moisture_min"] - 10) else "MEDIUM",
            title=f"Low Soil Moisture on {farm['name']}",
            message=f"{crop} moisture is {moisture}% (Below ideal min of {farm['ideal_moisture_min']}%). Irrigation required soon.",
            category="MOISTURE_DEFICIT"
        )
    elif moisture > farm["ideal_moisture_max"]:
        add_alert(
            farm_id=farm_id,
            severity="MEDIUM",
            title=f"Excessive Soil Moisture on {farm['name']}",
            message=f"{crop} moisture is {moisture}% (Above ideal max of {farm['ideal_moisture_max']}%). Stop irrigation to avoid root rot.",
            category="OVERWATERING"
        )

    if temp > farm["ideal_temp_max"]:
        add_alert(
            farm_id=farm_id,
            severity="HIGH",
            title=f"Thermal Stress Warning on {farm['name']}",
            message=f"Temperature reached {temp}°C (Exceeds crop threshold of {farm['ideal_temp_max']}°C). High evapotranspiration rate.",
            category="HEAT_STRESS"
        )

    # Pest / Disease Risk Combo (e.g. Blight risk: Temp 20-26°C + Humidity > 80%)
    if 20.0 <= temp <= 27.0 and curr["humidity"] > 78.0:
        add_alert(
            farm_id=farm_id,
            severity="MEDIUM",
            title=f"Fungal / Blight Risk Detected on {farm['name']}",
            message=f"High humidity ({curr['humidity']}%) combined with {temp}°C temperature creates high risk of fungal infection for {crop}.",
            category="DISEASE_RISK"
        )

def add_alert(farm_id: str, severity: str, title: str, message: str, category: str):
    # Prevent duplicate identical alert within last 5 minutes
    now_ts = datetime.now()
    for a in reversed(state.alerts[-10:]):
        if a["farm_id"] == farm_id and a["category"] == category:
            past_t = datetime.fromisoformat(a["timestamp"])
            if (now_ts - past_t).total_seconds() < 300:
                return # skip duplicate

    alert = {
        "id": f"ALT-{int(time.time()*1000)}",
        "farm_id": farm_id,
        "farm_name": state.farms[farm_id]["name"],
        "severity": severity, # CRITICAL, HIGH, MEDIUM, INFO
        "title": title,
        "message": message,
        "category": category,
        "timestamp": now_ts.isoformat()
    }
    state.alerts.insert(0, alert)
    if len(state.alerts) > 50:
        state.alerts.pop()

# -----------------------------------------------------------------------------
# Smart Rain-Aware Irrigation & Water Requirement Engine
# -----------------------------------------------------------------------------
def calculate_irrigation_demand(farm_id: str) -> Dict[str, Any]:
    if farm_id not in state.farms:
        raise HTTPException(status_code=404, detail="Farm not found")

    farm = state.farms[farm_id]
    curr = farm["current"]

    current_m = curr["soil_moisture"]
    target_m = (farm["ideal_moisture_min"] + farm["ideal_moisture_max"]) / 2.0

    # Convert area in acres to sq meters (1 acre = 4046.86 m2)
    area_m2 = farm["area_acres"] * 4046.86
    root_depth = farm["root_depth_m"]

    # Soil Water Deficit calculation
    # 1% moisture deficit in root zone depth = (0.01 * root_depth_m * area_m2) m3 water = 10 * root_depth * area Litres
    moisture_deficit_pct = max(0.0, target_m - current_m)
    gross_litres_needed = moisture_deficit_pct * 10.0 * root_depth * area_m2

    # Rain-Aware Deduction Logic (Key Differentiator)
    forecast_rain_mm = farm.get("forecast_rain_6h_mm", 0.0)
    # 1 mm rain on 1 m2 = 1 Litre. Soil absorption efficiency ~ 80%
    rain_effective_litres = forecast_rain_mm * area_m2 * 0.8

    net_litres_needed = max(0.0, gross_litres_needed - rain_effective_litres)
    water_saved_litres = min(gross_litres_needed, rain_effective_litres) if forecast_rain_mm > 0 else 0.0
    cost_saved_inr = round(water_saved_litres * 0.02, 2) # approx ₹0.02 per Liter pumping/energy cost

    # Irrigation Decision
    if current_m >= farm["ideal_moisture_min"]:
        status = "NO_IRRIGATION_NEEDED"
        recommendation = "Soil moisture is currently optimal. No irrigation required."
    elif forecast_rain_mm > 5.0 and net_litres_needed < (gross_litres_needed * 0.3):
        status = "SKIP_IRRIGATION_RAIN_FORECAST"
        recommendation = f"RAIN AWARENESS: Moisture is low ({current_m}%), but {forecast_rain_mm} mm rain is expected in 6 hrs. SKIP irrigation to save ~{int(gross_litres_needed):,} Litres (₹{cost_saved_inr})."
        # Record global savings counter
        state.total_water_saved_litres += water_saved_litres
        state.total_money_saved_inr += cost_saved_inr
    else:
        status = "IRRIGATION_REQUIRED"
        recommendation = f"Apply {int(net_litres_needed):,} Litres of water to achieve optimal soil moisture ({int(target_m)}%)."

    return {
        "farm_id": farm_id,
        "farm_name": farm["name"],
        "crop": farm["crop"],
        "current_moisture_pct": current_m,
        "target_moisture_pct": target_m,
        "gross_litres_needed": round(gross_litres_needed, 1),
        "forecast_rain_6h_mm": forecast_rain_mm,
        "rain_effective_litres": round(rain_effective_litres, 1),
        "net_litres_needed": round(net_litres_needed, 1),
        "water_saved_litres": round(water_saved_litres, 1),
        "cost_saved_inr": cost_saved_inr,
        "status": status,
        "recommendation": recommendation,
        "calculated_at": datetime.now().isoformat()
    }

# -----------------------------------------------------------------------------
# 24-Hour Machine Learning Soil Moisture Forecasting Model
# -----------------------------------------------------------------------------
def predict_24h_moisture(farm_id: str) -> Dict[str, Any]:
    """Uses polynomial regression over telemetry history to predict soil moisture for next 24 hours."""
    if farm_id not in state.farms:
        raise HTTPException(status_code=404, detail="Farm not found")

    hist = state.history.get(farm_id, [])
    farm = state.farms[farm_id]
    min_moisture = farm["ideal_moisture_min"]

    if len(hist) < 5:
        # Fallback linear estimation if history is short
        current_m = farm["current"]["soil_moisture"]
        predictions = []
        for h in range(1, 25):
            pred_m = max(15.0, current_m - (h * 0.35))
            predictions.append({"hour_ahead": h, "predicted_moisture": round(pred_m, 1)})
        return {
            "farm_id": farm_id,
            "predictions": predictions,
            "hours_until_critical": round(max(0, (current_m - min_moisture) / 0.35), 1),
            "model_type": "Linear Baseline Fallback"
        }

    # Fit regression model (Time offset in hours vs Soil Moisture)
    # Using pure python least squares for zero-dependency reliability
    X = list(range(len(hist)))
    Y = [item["soil_moisture"] for item in hist]

    n = len(X)
    mean_x = sum(X) / n
    mean_y = sum(Y) / n

    num = sum((X[i] - mean_x) * (Y[i] - mean_y) for i in range(n))
    den = sum((X[i] - mean_x) ** 2 for i in range(n))

    slope = num / den if den != 0 else -0.3
    intercept = mean_y - (slope * mean_x)

    # Force negative drying slope if slope is artificially positive due to irrigation
    effective_slope = min(slope, -0.1) if farm.get("simulation_mode") != "HEAVY_RAIN" else slope

    current_m = Y[-1]
    predictions = []
    eta_hours = None

    for h in range(1, 25):
        # Add small diurnal sinusoid to prediction for realism
        diurnal_factor = math.sin((datetime.now().hour + h - 8) * math.pi / 12) * 0.8
        pred_m = max(10.0, min(95.0, current_m + (effective_slope * h) + diurnal_factor))
        pred_m = round(pred_m, 1)

        predictions.append({
            "hour_ahead": h,
            "timestamp": (datetime.now() + timedelta(hours=h)).strftime("%H:00"),
            "predicted_moisture": pred_m
        })

        if pred_m <= min_moisture and eta_hours is None:
            eta_hours = h

    return {
        "farm_id": farm_id,
        "crop": farm["crop"],
        "ideal_min_threshold": min_moisture,
        "current_moisture": current_m,
        "drying_rate_per_hour": round(abs(effective_slope), 2),
        "hours_until_critical_irrigation": eta_hours if eta_hours is not None else ">24h",
        "predictions": predictions,
        "model_type": "Ordinary Least Squares Regression"
    }

# -----------------------------------------------------------------------------
# Multilingual AI Advisory Engine (EN, HI, MR)
# -----------------------------------------------------------------------------
def generate_crop_advisory(farm_id: str, lang: str = "en") -> Dict[str, Any]:
    if farm_id not in state.farms:
        raise HTTPException(status_code=404, detail="Farm not found")

    farm = state.farms[farm_id]
    irr = calculate_irrigation_demand(farm_id)
    pred = predict_24h_moisture(farm_id)

    crop = farm["crop"]
    loc = farm["location"]
    moist = farm["current"]["soil_moisture"]
    temp = farm["current"]["temperature"]
    rain_6h = farm["forecast_rain_6h_mm"]
    eta = pred["hours_until_critical_irrigation"]

    # Templates for 3 languages
    if lang == "hi": # Hindi
        title = f"{loc} - {crop} सलाह"
        if irr["status"] == "SKIP_IRRIGATION_RAIN_FORECAST":
            advice = f"स्मार्ट निर्णय: मिट्टी की नमी {moist}% है। अगले 6 घंटों में {rain_6h} मिमी बारिश का अनुमान है। सिंचाई रोकें! इससे ~{int(irr['gross_litres_needed']):,} लीटर पानी और ₹{irr['cost_saved_inr']} की बचत होगी।"
        elif irr["status"] == "IRRIGATION_REQUIRED":
            advice = f"ध्यान दें: {crop} के लिए मिट्टी की नमी ({moist}%) न्यूनतम स्तर ({farm['ideal_moisture_min']}%) से नीचे है। लगभग {eta} घंटों में सिंचाई की आवश्यकता होगी। {int(irr['net_litres_needed']):,} लीटर पानी दें।"
        else:
            advice = f"स्थिति सामान्य है: {crop} का स्वास्थ्य अच्छा है। वर्तमान तापमान {temp}°C और नमी {moist}% आदर्श सीमा में है। अभी सिंचाई की आवश्यकता नहीं है।"

    elif lang == "mr": # Marathi
        title = f"{loc} - {crop} शेती सल्ला"
        if irr["status"] == "SKIP_IRRIGATION_RAIN_FORECAST":
            advice = f"स्मार्ट निर्णय: मातीतील ओलसरपणा {moist}% आहे. पुढील 6 तासांत {rain_6h} मिमी पावसाची शक्यता आहे. सिंचन पुढे ढकला! यामुळे ~{int(irr['gross_litres_needed']):,} लीटर पाणी आणि ₹{irr['cost_saved_inr']} ची बचत होईल."
        elif irr["status"] == "IRRIGATION_REQUIRED":
            advice = f"महत्त्वाची सूचना: {crop} पिकासाठी मातीतील ओलसरपणा ({moist}%) आवश्यक मर्यादेपेक्षा ({farm['ideal_moisture_min']}%) कमी आहे. सुमारे {eta} तासांत पाणी देणे आवश्यक आहे. {int(irr['net_litres_needed']):,} लीटर पाणी द्या."
        else:
            advice = f"परिस्थिती उत्तम: {crop} पिक उत्तम स्थितीत आहे. सध्याचे तापमान {temp}°C आणि ओलसरपणा {moist}% योग्य प्रमाणात आहे. आता सिंचनाची गरज नाही."

    else: # English
        title = f"{loc} {crop} Field Advisory"
        if irr["status"] == "SKIP_IRRIGATION_RAIN_FORECAST":
            advice = f"SMART ACTION: Soil moisture is at {moist}%. Forecast shows {rain_6h} mm rain in 6 hours. SKIP irrigation to save ~{int(irr['gross_litres_needed']):,} Litres of water and ₹{irr['cost_saved_inr']} in pumping costs."
        elif irr["status"] == "IRRIGATION_REQUIRED":
            advice = f"ACTION REQUIRED: Soil moisture ({moist}%) has dropped below optimal threshold ({farm['ideal_moisture_min']}%). Moisture deficit critical in ~{eta} hours. Recommended dose: {int(irr['net_litres_needed']):,} Litres."
        else:
            advice = f"OPTIMAL CONDITIONS: {crop} crop health is optimal. Temp ({temp}°C) and moisture ({moist}%) are well within target bounds. No irrigation needed."

    return {
        "farm_id": farm_id,
        "language": lang,
        "title": title,
        "advisory_text": advice,
        "irrigation_status": irr["status"],
        "generated_at": datetime.now().isoformat()
    }

# -----------------------------------------------------------------------------
# REST API Endpoints
# -----------------------------------------------------------------------------
@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Smart Agriculture Virtual IoT Monitoring System",
        "tick": state.simulation_tick,
        "farms_count": len(state.farms),
        "timestamp": datetime.now().isoformat()
    }

@app.get("/api/farms")
def get_farms():
    # Trigger a simulation step on state read so values move live
    run_simulation_tick()
    return {
        "farms": list(state.farms.values()),
        "total_water_saved_litres": round(state.total_water_saved_litres, 1),
        "total_money_saved_inr": round(state.total_money_saved_inr, 2),
        "simulation_tick": state.simulation_tick
    }

@app.get("/api/farms/{farm_id}")
def get_farm(farm_id: str):
    if farm_id not in state.farms:
        raise HTTPException(status_code=404, detail="Farm not found")
    return state.farms[farm_id]

@app.post("/api/simulate/{farm_id}/{mode}")
def set_simulation_mode(farm_id: str, mode: str):
    if farm_id not in state.farms:
        raise HTTPException(status_code=404, detail="Farm not found")
    valid_modes = ["NORMAL", "HEATWAVE", "HEAVY_RAIN", "DROUGHT", "SENSOR_FAILURE"]
    if mode.upper() not in valid_modes:
        raise HTTPException(status_code=400, detail=f"Invalid mode. Choose from {valid_modes}")

    state.farms[farm_id]["simulation_mode"] = mode.upper()
    run_simulation_tick()
    return {
        "status": "success",
        "farm_id": farm_id,
        "new_mode": mode.upper(),
        "updated_farm": state.farms[farm_id]
    }

@app.get("/api/irrigation/{farm_id}")
def get_irrigation(farm_id: str):
    return calculate_irrigation_demand(farm_id)

@app.get("/api/forecast/{farm_id}")
def get_forecast(farm_id: str):
    return predict_24h_moisture(farm_id)

@app.get("/api/advisory/{farm_id}")
def get_advisory(farm_id: str, lang: str = "en"):
    return generate_crop_advisory(farm_id, lang)

@app.get("/api/alerts")
def get_alerts():
    return {"alerts": state.alerts}

@app.get("/api/history/{farm_id}")
def get_history(farm_id: str):
    if farm_id not in state.history:
        raise HTTPException(status_code=404, detail="No history found")
    return {"history": state.history[farm_id]}

# -----------------------------------------------------------------------------
# Complete Single-Page Application Dashboard (HTML/JS/CSS)
# -----------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def index_page():
    html_content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>AgriSense IoT — Virtual Farm & AI Irrigation System</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@tabler/icons-webfont@2.36.0/tabler-icons.min.css">
  <style>
    :root {
      --bg-primary: #0f172a;
      --bg-card: #1e293b;
      --bg-card-hover: #334155;
      --accent-green: #10b981;
      --accent-blue: #3b82f6;
      --accent-amber: #f59e0b;
      --accent-red: #ef4444;
      --text-main: #f8fafc;
      --text-muted: #94a3b8;
      --border-color: #334155;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    body { background-color: var(--bg-primary); color: var(--text-main); min-height: 100vh; padding-bottom: 60px; }

    header {
      background: linear-gradient(90deg, #064e3b 0%, #0f172a 100%);
      padding: 1rem 2rem;
      border-bottom: 1px solid var(--border-color);
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 1rem;
    }
    .brand { display: flex; align-items: center; gap: 0.75rem; font-size: 1.3rem; font-weight: 700; color: #34d399; }
    .savings-badge {
      background: rgba(16, 185, 129, 0.15);
      border: 1px solid var(--accent-green);
      padding: 0.5rem 1rem;
      border-radius: 9999px;
      font-size: 0.9rem;
      display: flex;
      gap: 1rem;
      align-items: center;
    }

    .container { max-width: 1400px; margin: 0 auto; padding: 1.5rem; display: flex; flex-direction: column; gap: 1.5rem; }

    /* Top Metrics Bar */
    .metrics-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; }
    .metric-card {
      background: var(--bg-card);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 1.25rem;
      display: flex;
      align-items: center;
      gap: 1rem;
    }
    .metric-icon { font-size: 2rem; width: 50px; height: 50px; border-radius: 10px; display: flex; align-items: center; justify-content: center; background: rgba(255,255,255,0.05); }
    .metric-val { font-size: 1.5rem; font-weight: 700; margin-top: 0.2rem; }
    .metric-lbl { font-size: 0.85rem; color: var(--text-muted); }

    /* Main Grid */
    .dashboard-grid { display: grid; grid-template-columns: 1fr 380px; gap: 1.5rem; }
    @media (max-width: 1024px) { .dashboard-grid { grid-template-columns: 1fr; } }

    /* Farm Cards */
    .farm-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; }
    .farm-card {
      background: var(--bg-card);
      border: 1px solid var(--border-color);
      border-radius: 12px;
      padding: 1.25rem;
      cursor: pointer;
      transition: all 0.2s ease;
      position: relative;
    }
    .farm-card:hover, .farm-card.active { border-color: var(--accent-green); background: var(--bg-card-hover); }
    .farm-card.active::before {
      content: ''; position: absolute; left: 0; top: 12px; bottom: 12px; width: 4px; background: var(--accent-green); border-radius: 0 4px 4px 0;
    }
    .farm-head { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 1rem; }
    .farm-name { font-weight: 600; font-size: 1.1rem; }
    .farm-crop { font-size: 0.8rem; color: #34d399; background: rgba(52, 211, 153, 0.1); padding: 2px 8px; border-radius: 4px; display: inline-block; margin-top: 2px; }
    .status-pill { font-size: 0.75rem; padding: 4px 8px; border-radius: 9999px; font-weight: 600; text-transform: uppercase; }
    .status-NORMAL { background: rgba(16, 185, 129, 0.2); color: #34d399; }
    .status-WARNING_HEATWAVE, .status-WARNING_DROUGHT { background: rgba(245, 158, 11, 0.2); color: #fbbf24; }
    .status-RAIN_ACTIVE { background: rgba(59, 130, 246, 0.2); color: #60a5fa; }
    .status-FAULTY_SENSOR { background: rgba(239, 68, 68, 0.2); color: #f87171; }

    .telemetry-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; font-size: 0.9rem; margin-top: 0.75rem; }
    .tel-item { background: rgba(0,0,0,0.2); padding: 0.5rem 0.75rem; border-radius: 6px; }
    .tel-val { font-weight: 700; font-size: 1.1rem; margin-top: 2px; }

    /* Simulation Control Buttons */
    .sim-controls { display: flex; gap: 0.5rem; margin-top: 1rem; flex-wrap: wrap; }
    .btn-sim {
      font-size: 0.75rem; padding: 5px 10px; border-radius: 6px; border: 1px solid var(--border-color); background: rgba(255,255,255,0.05); color: var(--text-main); cursor: pointer; transition: 0.15s;
    }
    .btn-sim:hover { background: rgba(255,255,255,0.15); }
    .btn-heat { border-color: var(--accent-amber); color: #fbbf24; }
    .btn-rain { border-color: var(--accent-blue); color: #60a5fa; }
    .btn-fault { border-color: var(--accent-red); color: #f87171; }

    /* Details Panel & Chart */
    .panel-card { background: var(--bg-card); border: 1px solid var(--border-color); border-radius: 12px; padding: 1.5rem; display: flex; flex-direction: column; gap: 1.25rem; }
    .panel-title { font-size: 1.1rem; font-weight: 600; display: flex; align-items: center; justify-content: space-between; }

    .advisory-box {
      background: rgba(16, 185, 129, 0.08);
      border-left: 4px solid var(--accent-green);
      padding: 1rem;
      border-radius: 0 8px 8px 0;
      font-size: 0.95rem;
      line-height: 1.5;
    }
    .lang-selector { display: flex; gap: 4px; }
    .btn-lang { font-size: 0.75rem; padding: 2px 8px; border-radius: 4px; background: rgba(255,255,255,0.1); border: none; color: white; cursor: pointer; }
    .btn-lang.active { background: var(--accent-green); font-weight: 700; }

    /* Alert Feed */
    .alert-feed { display: flex; flex-direction: column; gap: 0.75rem; max-height: 350px; overflow-y: auto; padding-right: 4px; }
    .alert-item { background: rgba(0,0,0,0.25); border-left: 3px solid #64748b; padding: 0.75rem; border-radius: 0 6px 6px 0; font-size: 0.85rem; }
    .alert-HIGH { border-color: var(--accent-red); }
    .alert-MEDIUM { border-color: var(--accent-amber); }
    .alert-title { font-weight: 600; color: var(--text-main); margin-bottom: 2px; }

    /* Integrated ARC Drill Pill */
    #arc-drill-pill {
      position: fixed; bottom: 20px; right: 20px; z-index: 9999;
      background: #0f172a; border: 1px solid var(--accent-green); box-shadow: 0 10px 25px rgba(0,0,0,0.5);
      border-radius: 30px; padding: 8px 16px; cursor: pointer; display: flex; align-items: center; gap: 8px;
      font-size: 0.85rem; font-weight: 600; color: #34d399; transition: transform 0.2s;
    }
    #arc-drill-pill:hover { transform: scale(1.05); }
    #arc-drill-modal {
      display: none; position: fixed; bottom: 70px; right: 20px; z-index: 9999;
      width: 340px; background: #1e293b; border: 1px solid var(--border-color); border-radius: 12px;
      padding: 1rem; box-shadow: 0 20px 40px rgba(0,0,0,0.6); color: var(--text-main); font-size: 0.85rem;
    }
    .drill-btn { width: 100%; padding: 8px; margin-top: 8px; border-radius: 6px; border: none; font-weight: 600; cursor: pointer; }
    .btn-crash { background: var(--accent-red); color: white; }
    .btn-corrupt { background: var(--accent-amber); color: black; }
  </style>
</head>
<body>

  <header>
    <div class="brand">
      <i class="ti ti-sprout" style="font-size:1.8rem"></i>
      <div>
        <div>AgriSense IoT</div>
        <div style="font-size: 0.75rem; color: var(--text-muted); font-weight: 400">Virtual Farm & Rain-Aware Smart Irrigation System</div>
      </div>
    </div>
    <div class="savings-badge">
      <div><i class="ti ti-droplet" style="color:#60a5fa"></i> Saved: <strong id="val-water-saved">48,500 L</strong></div>
      <div><i class="ti ti-currency-rupee" style="color:#34d399"></i> Saved: <strong id="val-money-saved">₹970.00</strong></div>
    </div>
  </header>

  <div class="container">

    <!-- Top System Metrics -->
    <div class="metrics-grid">
      <div class="metric-card">
        <div class="metric-icon" style="color: #34d399"><i class="ti ti-map-pin"></i></div>
        <div>
          <div class="metric-lbl">Active Fields</div>
          <div class="metric-val" id="met-fields">5 Plots</div>
        </div>
      </div>
      <div class="metric-card">
        <div class="metric-icon" style="color: #60a5fa"><i class="ti ti-cloud-rain"></i></div>
        <div>
          <div class="metric-lbl">Rain-Aware Savings</div>
          <div class="metric-val" id="met-rain-savings">3 Fields</div>
        </div>
      </div>
      <div class="metric-card">
        <div class="metric-icon" style="color: #fbbf24"><i class="ti ti-alert-triangle"></i></div>
        <div>
          <div class="metric-lbl">Active Alerts</div>
          <div class="metric-val" id="met-alerts">2 Active</div>
        </div>
      </div>
      <div class="metric-card">
        <div class="metric-icon" style="color: #a78bfa"><i class="ti ti-shield-check"></i></div>
        <div>
          <div class="metric-lbl">ARC Self-Healing</div>
          <div class="metric-val" style="color:#34d399">ONLINE</div>
        </div>
      </div>
    </div>

    <!-- Main Section -->
    <div class="dashboard-grid">

      <!-- Left Column: Farm Grid & Prediction Chart -->
      <div style="display: flex; flex-direction: column; gap: 1.5rem;">

        <div>
          <h2 style="font-size: 1.1rem; font-weight: 600; margin-bottom: 0.75rem; display: flex; justify-content: space-between;">
            <span>Virtual IoT Farms (Real-Time Physics Simulation)</span>
            <span style="font-size: 0.8rem; color: var(--text-muted)">Ticks: <span id="sim-tick-count">0</span></span>
          </h2>
          <div class="farm-cards" id="farm-cards-container">
            <!-- Dynamically populated -->
          </div>
        </div>

        <!-- 24-Hour Prediction Chart Card -->
        <div class="panel-card">
          <div class="panel-title">
            <span>24-Hour ML Soil Moisture Prediction Model</span>
            <span style="font-size:0.8rem; color:var(--accent-green)" id="chart-model-type">Ordinary Least Squares</span>
          </div>
          <div style="height: 240px; position: relative;">
            <canvas id="predictionChart"></canvas>
          </div>
        </div>

      </div>

      <!-- Right Column: AI Advisory & Alert Stream -->
      <div style="display: flex; flex-direction: column; gap: 1.5rem;">

        <!-- Intelligent Advisory -->
        <div class="panel-card">
          <div class="panel-title">
            <span>Crop & Rain-Aware Advisory</span>
            <div class="lang-selector">
              <button class="btn-lang active" onclick="setLang('en')">EN</button>
              <button class="btn-lang" onclick="setLang('hi')">HI</button>
              <button class="btn-lang" onclick="setLang('mr')">MR</button>
            </div>
          </div>

          <div class="advisory-box" id="advisory-text">
            Loading field advisory...
          </div>

          <div style="font-size: 0.85rem; border-top: 1px solid var(--border-color); padding-top: 0.75rem;" id="irrigation-breakdown">
            <!-- Breakdown stats -->
          </div>
        </div>

        <!-- Anomaly Alert Feed -->
        <div class="panel-card">
          <div class="panel-title">
            <span>Live Anomaly & Risk Feed</span>
            <i class="ti ti-bell-ringing" style="color:var(--accent-amber)"></i>
          </div>
          <div class="alert-feed" id="alert-feed-container">
            <!-- Dynamically populated -->
          </div>
        </div>

      </div>

    </div>

  </div>

  <!-- Integrated ARC Crash Drill Controller Pill -->
  <div id="arc-drill-pill" onclick="toggleDrillModal()">
    <i class="ti ti-activity-heartbeat"></i> ARC Crash Drill
  </div>

  <div id="arc-drill-modal">
    <div style="display:flex; justify-content:space-between; font-weight:700; margin-bottom:0.5rem">
      <span>ARC Process Supervisor</span>
      <span style="color:#34d399; font-size:0.75rem">● Healthy</span>
    </div>
    <p style="font-size:0.75rem; color:var(--text-muted); line-height:1.4">
      Simulate a sudden process crash or file corruption on Render to demonstrate zero-downtime self-healing & snapshot rollback.
    </p>
    <button class="drill-btn btn-crash" onclick="triggerCrash()">Crash Backend Process</button>
    <button class="drill-btn btn-corrupt" onclick="triggerCorrupt()">Corrupt Data + Crash</button>
    <div id="drill-status-msg" style="font-size:0.75rem; color:var(--accent-amber); margin-top:8px"></div>
  </div>

  <script>
    let activeFarmId = 'FARM-01';
    let activeLang = 'en';
    let predictionChart = null;

    async function fetchDashboardData() {
      try {
        const res = await fetch('/api/farms');
        const data = await res.json();

        document.getElementById('val-water-saved').innerText = Math.round(data.total_water_saved_litres).toLocaleString() + ' L';
        document.getElementById('val-money-saved').innerText = '₹' + data.total_money_saved_inr.toFixed(2);
        document.getElementById('sim-tick-count').innerText = data.simulation_tick;

        renderFarmCards(data.farms);
        updateAdvisory();
        updateForecastChart();
        fetchAlerts();
      } catch (e) {
        console.error('Fetch error:', e);
      }
    }

    function renderFarmCards(farms) {
      const container = document.getElementById('farm-cards-container');
      container.innerHTML = farms.map(f => {
        const isActive = f.id === activeFarmId ? 'active' : '';
        const curr = f.current;
        return `
          <div class="farm-card ${isActive}" onclick="selectFarm('${f.id}')">
            <div class="farm-head">
              <div>
                <div class="farm-name">${f.name}</div>
                <div class="farm-crop">${f.crop} (${f.area_acres} Acres)</div>
              </div>
              <span class="status-pill status-${curr.sensor_status}">${curr.sensor_status.replace('WARNING_', '')}</span>
            </div>

            <div class="telemetry-row">
              <div class="tel-item">
                <div style="font-size:0.75rem; color:var(--text-muted)">Soil Moisture</div>
                <div class="tel-val" style="color: ${curr.soil_moisture < f.ideal_moisture_min ? '#f87171' : '#34d399'}">${curr.soil_moisture}%</div>
              </div>
              <div class="tel-item">
                <div style="font-size:0.75rem; color:var(--text-muted)">Temperature</div>
                <div class="tel-val">${curr.temperature}°C</div>
              </div>
            </div>

            <div class="sim-controls" onclick="event.stopPropagation()">
              <button class="btn-sim btn-heat" onclick="setSimMode('${f.id}', 'HEATWAVE')">Heatwave</button>
              <button class="btn-sim btn-rain" onclick="setSimMode('${f.id}', 'HEAVY_RAIN')">Rain</button>
              <button class="btn-sim btn-fault" onclick="setSimMode('${f.id}', 'SENSOR_FAILURE')">Fail</button>
              <button class="btn-sim" onclick="setSimMode('${f.id}', 'NORMAL')">Reset</button>
            </div>
          </div>
        `;
      }).join('');
    }

    async function selectFarm(id) {
      activeFarmId = id;
      fetchDashboardData();
    }

    async function setSimMode(farmId, mode) {
      await fetch(`/api/simulate/${farmId}/${mode}`, { method: 'POST' });
      fetchDashboardData();
    }

    function setLang(lang) {
      activeLang = lang;
      document.querySelectorAll('.btn-lang').forEach(b => b.classList.remove('active'));
      event.target.classList.add('active');
      updateAdvisory();
    }

    async function updateAdvisory() {
      try {
        const resAdv = await fetch(`/api/advisory/${activeFarmId}?lang=${activeLang}`);
        const adv = await resAdv.json();

        document.getElementById('advisory-text').innerText = adv.advisory_text;

        const resIrr = await fetch(`/api/irrigation/${activeFarmId}`);
        const irr = await resIrr.json();

        document.getElementById('irrigation-breakdown').innerHTML = `
          <div style="display:flex; justify-content:space-between; margin-bottom:4px">
            <span>Target Moisture Bound:</span> <strong>${irr.target_moisture_pct}%</strong>
          </div>
          <div style="display:flex; justify-content:space-between; margin-bottom:4px">
            <span>Water Needed:</span> <strong>${Math.round(irr.gross_litres_needed).toLocaleString()} L</strong>
          </div>
          <div style="display:flex; justify-content:space-between; color: ${irr.forecast_rain_6h_mm > 0 ? '#60a5fa' : 'inherit'}">
            <span>Rain Forecast (6h):</span> <strong>${irr.forecast_rain_6h_mm} mm</strong>
          </div>
        `;
      } catch (e) {}
    }

    async function updateForecastChart() {
      try {
        const res = await fetch(`/api/forecast/${activeFarmId}`);
        const data = await res.json();

        const labels = data.predictions.map(p => p.timestamp || `+${p.hour_ahead}h`);
        const values = data.predictions.map(p => p.predicted_moisture);

        if (!predictionChart) {
          const ctx = document.getElementById('predictionChart').getContext('2d');
          predictionChart = new Chart(ctx, {
            type: 'line',
            data: {
              labels: labels,
              datasets: [{
                label: 'Predicted Soil Moisture (%)',
                data: values,
                borderColor: '#10b981',
                backgroundColor: 'rgba(16, 185, 129, 0.1)',
                fill: true,
                tension: 0.3
              }, {
                label: 'Ideal Min Threshold',
                data: Array(labels.length).fill(data.ideal_min_threshold),
                borderColor: '#ef4444',
                borderDash: [5, 5],
                fill: false
              }]
            },
            options: {
              responsive: true,
              maintainAspectRatio: false,
              scales: {
                y: { min: 10, max: 100, grid: { color: '#334155' }, ticks: { color: '#94a3b8' } },
                x: { grid: { color: '#334155' }, ticks: { color: '#94a3b8' } }
              },
              plugins: { legend: { labels: { color: '#f8fafc' } } }
            }
          });
        } else {
          predictionChart.data.labels = labels;
          predictionChart.data.datasets[0].data = values;
          predictionChart.data.datasets[1].data = Array(labels.length).fill(data.ideal_min_threshold);
          predictionChart.update();
        }
      } catch (e) {}
    }

    async function fetchAlerts() {
      try {
        const res = await fetch('/api/alerts');
        const data = await res.json();
        const container = document.getElementById('alert-feed-container');

        container.innerHTML = data.alerts.map(a => `
          <div class="alert-item alert-${a.severity}">
            <div class="alert-title">${a.title}</div>
            <div style="color:var(--text-muted)">${a.message}</div>
            <div style="font-size:0.7rem; color:var(--text-muted); margin-top:4px">${new Date(a.timestamp).toLocaleTimeString()}</div>
          </div>
        `).join('');
      } catch (e) {}
    }

    function toggleDrillModal() {
      const m = document.getElementById('arc-drill-modal');
      m.style.display = m.style.display === 'block' ? 'none' : 'block';
    }

    async function triggerCrash() {
      document.getElementById('drill-status-msg').innerText = 'Triggering process kill...';
      try {
        await fetch('/__drill/crash', { method: 'POST' });
      } catch(e) {}
      setTimeout(() => location.reload(), 1500);
    }

    async function triggerCorrupt() {
      document.getElementById('drill-status-msg').innerText = 'Corrupting JSON state & crashing...';
      try {
        await fetch('/__drill/corrupt', { method: 'POST' });
      } catch(e) {}
      setTimeout(() => location.reload(), 2000);
    }

    // Auto-refresh every 4 seconds
    setInterval(fetchDashboardData, 4000);
    fetchDashboardData();
  </script>
</body>
</html>"""
    return HTMLResponse(content=html_content)

if __name__ == "__main__":
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    logger.info(f"Starting Smart Agriculture FastAPI Server on port {args.port}...")
    # IMPORTANT: Always run on APP_PORT (8001), never on $PORT (render PORT)
    # ARC acts as reverse proxy from $PORT -> APP_PORT
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=args.port,
        access_log=True,
        log_level="info",
    )
