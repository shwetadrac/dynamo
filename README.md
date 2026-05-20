# DynaMo MVP — Context-Aware Ad Campaign Manager

A real-time weather-based ad orchestration system for CoolSip's summer campaign across 4 Indian cities.

## 🚀 Quick Start

### 1. Install Dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Run the Application

```bash
python main.py
```

The application will:
- Initialize the database with 12 line items
- Fetch real-time weather for Mumbai, Delhi, Bangalore, Chennai
- Start the scheduler (runs every 15 minutes)
- Serve the dashboard at **http://localhost:8000**

### 3. Access the Dashboard

Open your browser to: **http://localhost:8000**

API documentation: **http://localhost:8000/docs**

## 📊 What It Does

DynaMo automatically activates and pauses ad creatives based on real-time weather:

- **Hot weather (temp ≥ threshold)** → Show "Beat the heat" (iced drinks)
- **Rainy weather (precip > 0mm)** → Show "Rainy day pick-me-up" (hot beverages)
- **Normal weather** → Show "Refresh anytime" (generic)

### City-Specific Thresholds

The system uses different temperature thresholds per city (not uniform 35°C):

| City | Threshold | Why |
|------|-----------|-----|
| Mumbai | 33°C | Coastal humidity makes it feel hotter |
| Delhi | 38°C | Residents adapted to 40°C+ summers |
| Bangalore | 31°C | Temperate climate, rarely exceeds 33°C |
| Chennai | 35°C | Tropical baseline |

## 🏗️ Architecture

### Files

- `main.py` — FastAPI app, endpoints, dashboard HTML
- `database.py` — SQLite database operations (3 tables)
- `weather.py` — Weather fetching with Open-Meteo (primary) and OpenWeatherMap (fallback)
- `decision.py` — Decision engine that determines which ads should run
- `line_items.csv` — Initial seed data (12 line items)
- `dynamo.db` — SQLite database (auto-created)

### Database Schema

**line_items** — Creative × city pairings with state, bid, budget, manual overrides

**transition_log** — Audit trail of all state changes with reasons and weather context

**weather_cache** — Latest weather data per city (reused for 14 minutes to reduce API calls)

## 🎛️ Features

### Real-Time Weather Fetching

- Fetches weather every 15 minutes (configurable)
- 3-second timeout per city
- Automatic fallback to OpenWeatherMap if Open-Meteo fails
- Uses cache if data is < 14 minutes old
- Pauses all ads if weather data unavailable for > 15 minutes

### Manual Overrides

The CMO can manually override any line item via the dashboard:

- **Force Active** — Keep ad running regardless of weather (24 hours)
- **Force Paused** — Keep ad paused regardless of weather (24 hours)
- **Auto** — Resume normal weather-based automation

Overrides are respected by the decision engine and logged in transition history.

### Dashboard Overview

**City Summary Cards (Top Row)**
Four dark-themed cards showing real-time status per city:
- City name in bold
- Condition badge with icon: 🔥 Hot (orange) / 🌧 Rainy (blue) / ☀️ Normal (green)
- Current temperature and precipitation
- Active vs paused line item counts (e.g., "1 active · 2 paused")
- Last checked timestamp

**Panel 1: Current State**
- All 12 line items with live weather data
- Active/paused badges with override indicators
- Temperature, precipitation, condition per city
- **City-specific thresholds** with tooltip hint explaining why thresholds differ
- Manual override dropdowns per line item

**Panel 2: Recent Transitions**
- Last 30 state changes, newest first
- Human-readable reasons (e.g., "Weather in Mumbai: 34°C (above 33°C threshold) → condition=hot → Beat the heat activated")
- Timestamp, city, creative, old→new state
- If no transitions: "No state changes yet — system running normally. Next check in: [countdown]"

**Panel 3: System Health**
- Last weather check timestamp
- Changes made in last cycle
- Next scheduled check countdown
- **API Source** — Shows "Open-Meteo (primary)" in green or "OpenWeatherMap (fallback)" in orange
- Status (operational / warnings)

## 🔌 API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | HTML dashboard with analytics |
| GET | `/?city=Mumbai&creative=Beat%20the%20heat` | Filtered dashboard |
| GET | `/api/line-items` | All line items (JSON) |
| GET | `/api/logs?limit=50&city=Mumbai` | Recent transitions with filters (JSON) |
| GET | `/api/weather` | Cached weather per city (JSON) |
| GET | `/api/analytics` | Analytics summary (state distribution, transitions by city/creative, etc.) |
| POST | `/api/run-now` | Manually trigger weather check |
| POST | `/api/override/{item_id}` | Set manual override (form: state=active/paused/auto) |

## 🧪 Testing

### Test Weather Fetching

```bash
curl http://localhost:8000/api/weather | python3 -m json.tool
```

### Test Manual Trigger

```bash
curl -X POST http://localhost:8000/api/run-now
```

### Test Line Items

```bash
curl http://localhost:8000/api/line-items | python3 -m json.tool
```

## 🌐 Deployment

### Option 1: Railway

1. Push code to GitHub
2. Connect Railway to your repo
3. Railway auto-detects Python and runs `uvicorn main:app`
4. Set environment variables if using OpenWeatherMap fallback:
   - `OPENWEATHER_API_KEY=your_key_here`

### Option 2: Render

1. Push code to GitHub
2. Create new Web Service on Render
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Add disk for persistent SQLite database

## ⚙️ Environment Variables (Optional)

- `OPENWEATHER_API_KEY` — OpenWeatherMap API key (for fallback)

If not set, fallback won't work, but Open-Meteo (primary) doesn't require a key.

## 📈 How It Works (Decision Flow)

```
Every 15 minutes:
1. Fetch weather for all 4 cities (parallel async calls)
2. Cache results with timestamp
3. For each line item:
   - Check manual override first (skip if active)
   - Determine city's weather condition (hot/rainy/normal)
   - Match creative to condition (C1→hot, C2→rainy, C3→normal)
   - Update state if changed
   - Log transition with full context
4. Update dashboard
```

## 🎯 Key Design Decisions

1. **City-specific thresholds** — Not uniform 35°C (challenged the brief's assumption)
2. **Cache reuse** — 4 API calls per cycle instead of 12 (one per city, not per line item)
3. **Manual override priority** — Human judgment overrides automation for 24 hours
4. **Human-readable reasons** — CMO can understand why each change happened
5. **Graceful degradation** — Fallback API → stale cache → pause all (safe failure mode)

## 📝 Notes

- This MVP represents the **orchestration layer only**. In production, state changes would trigger ad platform API calls (Google Ad Manager, The Trade Desk).
- The database state represents what **would be running** if integrated with an ad platform.
- Weather checks happen every 15 minutes by default (configurable in `main.py`).
- SQLite is perfect for MVP but should be migrated to PostgreSQL at 10K+ line items (connection pooling, multi-writer support).

## 🤝 For the Walkthrough

**Demo flow:**
1. Show dashboard — current state across all cities
2. Trigger manual weather check — watch state changes happen
3. Show transition logs — human-readable reasons
4. Set manual override — show automation respects it
5. Explain scale considerations (cache strategy, fallback API, city-specific thresholds)

**Key talking points:**
- City-specific thresholds (challenged uniform 35°C assumption)
- Fallback API strategy (reliability)
- Manual override priority (CMO control)
- Cache strategy (cost optimization: 4 calls instead of 12)
- System boundaries (orchestration vs audience targeting)

---

Built with ❤️ for YOptima's Product Manager Assessment
