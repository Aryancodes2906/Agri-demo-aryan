# AgriSense IoT - Virtual Farm & AI Irrigation System

A **software-only smart farming solution** that demonstrates zero-hardware IoT monitoring, rain-aware irrigation decisions, and self-healing backend via ARC (Automated Recovery Controller) for hackathon deployments.

---

## Quick Start (Local Testing)

```bash
cd smart_agri_app
chmod +x start.sh
./start.sh
# Then open http://localhost:8000 in your browser
```

Or run manually:

```bash
export APP_PORT=8001
export APP_CMD="python app.py --port 8001"
python3 arc.py
```

---

## Render One-Click Deploy

Push this repo to GitHub, then:

1. Sign in to [Render](https://render.com)
2. Click "New Web Service"
3. Connect your repo
4. Set Build Command: `pip install -r requirements.txt`
5. Set Start Command: `python3 arc.py`
6. Add Environment Variables:
   - `APP_PORT` = `8001`
   - `APP_CMD` = `python app.py --port 8001`
   - `HEALTH_PATH` = `/health`
7. Click "Create Web Service"

Your app will be at: `https://your-app-name.onrender.com`

---

## Features

### Virtual IoT Sensors
- Real-time simulation of soil moisture, temperature, humidity, rainfall, solar radiation
- Location-specific climate patterns for Nashik, Pune, Nagpur, Solapur, Kolhapur
- Five crops: Tomato, Sugarcane, Cotton, Wheat, Rice

### Rain-Aware Smart Irrigation
- Calculates exact water needs using soil water balance model
- **Forecast-aware decisions**: "Skip irrigation, save ₹₹ 175" if rain arrives
- Real-time money/water savings counter on dashboard

### ML Irrigation Prediction
- Ordinary Least Squares regression forecasts soil moisture for 24 hours
- Shows when irrigation becomes critical

### Multilingual AI Advisory
- English, Hindi (hi), Marathi (mr) advisories
- Personalized recommendations per field

### Integrated ARC Self-Healing Dashboard
- One-click "Crash Backend" test
- One-click "Corrupt Data + Crash" test  
- Real-time recovery timeline
- SHA-256 verified state snapshots

---

## API Endpoints

| Route | Method | Description |
|-------|--------|-------------|
| `/` | GET | Dashboard UI |
| `/health` | GET | Health check response |
| `/api/farms` | GET | List all farms with live telemetry |
| `/api/farms/{id}` | GET | Specific farm data |
| `/api/simulate/{id}/{mode}` | POST | Trigger heatwave, rain, drought, or sensor failure |
| `/api/irrigation/{id}` | GET | Rain-aware irrigation demand |
| `/api/forecast/{id}` | GET | 24-hour ML moisture prediction |
| `/api/advisory/{id}?lang=en` | GET | Localized crop advisory |
| `/api/alerts` | GET | Live anomaly alerts |
| `/__drill/status` | GET | ARC recovery dashboard |
| `/__drill/crash` | POST | Kill backend (ARC restarts it) |
| `/__drill/corrupt` | POST | Corrupt state file + crash + restore |

---

## Project Structure

```
smart_agri_app/
├── app.py          # FastAPI backend + full React-like dashboard
├── arc.py          # ARC supervisor: reverse proxy, crash drill, snapshot vault
├── requirements.txt
├── render.yaml
├── Dockerfile
├── start.sh
├── README.md
└── data/
    ├── farm_state.json       # Current farm states (mutable)
    └── farm_state.json.snapshot  # SHA-256 verified backup
```

---

## Demo Flow (What Judges See)

1. **Homepage**: Dashboard loads automatically, showing 5 fields with live telemetry charts
2. **Normal View**: All farms green, savings counter shows ₹970 saved
3. **Simulate Heatwave**: Click "Heatwave" on Nagpur (Cotton) → temperature spikes, soil moisture drops
4. **Alert Triggered**: Red amber indicator appears, alert feed shows "Low Soil Moisture"
5. **Rain-Aware Decision**: Advisory shows "Forecast 12mm rain in 6h, skip irrigation, **save 12,000 L ₹240**"
6. **Prediction Chart**: 24h chart shows moisture dropping below threshold
7. **ARC Crash Drill**: Click "Crash Backend" → overlay shows "Restoring state...", recovery in <1s
8. **Corrupt Data Drill**: Click it → state file restored from SHA-256 snapshot, system self-heals

---

## Technical Notes

- **Zero external databases**: All state is file-based JSON (works on Render free tier)
- **Self-healing only works when data files are used**: For Postgres/MongoDB, corrupt-data drill is disabled
- **Free tier compatible**: Render's free tier has ~1000 hours/month, enough for continuous demo

---

License: MIT (Feel free to fork & improve)