# DynaMo MVP — Claude Code Build Brief

## What you're building
A context-aware ad campaign manager called DynaMo. It automatically activates and pauses ad creatives based on real-time weather conditions across 4 Indian cities. The first customer is CoolSip, a beverage brand.

---

## Tech Stack
- **Backend:** Python, FastAPI
- **Database:** SQLite
- **Scheduler:** APScheduler (every 15 minutes)
- **Weather API:** Open-Meteo (primary, no API key), OpenWeatherMap (fallback)
- **Frontend:** Single HTML dashboard served by FastAPI (no React, no separate frontend)
- **Deployment:** Railway or Render

---

## Folder Structure
```
dynamo/
├── main.py
├── database.py
├── weather.py
├── decision.py
├── line_items.csv
├── requirements.txt
└── dynamo.db  (auto-created on first run)
```

---

## requirements.txt
```
fastapi
uvicorn
apscheduler
httpx
jinja2
python-multipart
```

---

## Database — 3 tables

### 1. line_items
| column | type | notes |
|---|---|---|
| id | INTEGER PK | |
| creative_id | TEXT | C1, C2, C3 |
| creative_name | TEXT | human readable |
| city | TEXT | Mumbai, Delhi, Bangalore, Chennai |
| state | TEXT | 'active' or 'paused' |
| bid | REAL | |
| daily_budget | REAL | |
| manual_override | TEXT | NULL = auto, 'active', or 'paused' |
| override_until | TEXT | ISO timestamp, NULL if no override |
| override_reason | TEXT | why CMO overrode |

### 2. transition_log
| column | type | notes |
|---|---|---|
| id | INTEGER PK AUTOINCREMENT | |
| line_item_id | INTEGER | |
| city | TEXT | |
| creative_name | TEXT | |
| old_state | TEXT | |
| new_state | TEXT | |
| reason | TEXT | plain English explanation |
| weather_temp | REAL | temp at time of decision |
| weather_precip | REAL | precipitation at time of decision |
| triggered_at | TEXT | ISO timestamp |

### 3. weather_cache
| column | type | notes |
|---|---|---|
| city | TEXT PK | |
| temp_c | REAL | |
| precip_mm | REAL | |
| condition | TEXT | 'hot', 'rainy', 'normal' |
| fetched_at | TEXT | ISO timestamp |

---

## line_items.csv (seed data)
```csv
id,creative_id,creative_name,city,state,bid,daily_budget
1,C1,Beat the heat,Mumbai,paused,1.20,500
2,C2,Rainy day pick-me-up,Mumbai,paused,1.10,500
3,C3,Refresh anytime,Mumbai,active,0.90,500
4,C1,Beat the heat,Delhi,paused,1.20,500
5,C2,Rainy day pick-me-up,Delhi,paused,1.10,500
6,C3,Refresh anytime,Delhi,active,0.90,500
7,C1,Beat the heat,Bangalore,paused,1.20,500
8,C2,Rainy day pick-me-up,Bangalore,paused,1.10,500
9,C3,Refresh anytime,Bangalore,active,0.90,500
10,C1,Beat the heat,Chennai,paused,1.20,500
11,C2,Rainy day pick-me-up,Chennai,paused,1.10,500
12,C3,Refresh anytime,Chennai,active,0.90,500
```

---

## City Coordinates
```python
CITY_COORDS = {
    "Mumbai":    (19.0760, 72.8777),
    "Delhi":     (28.6139, 77.2090),
    "Bangalore": (12.9716, 77.5946),
    "Chennai":   (13.0827, 80.2707),
}
```

---

## Decision Logic

### City-specific temperature thresholds (do NOT use uniform 35°C)
| City | Hot threshold | Reasoning |
|---|---|---|
| Mumbai | 33°C | Coastal humidity makes lower temps feel hotter |
| Delhi | 38°C | Heat-adapted population, 40°C+ summers are normal |
| Bangalore | 31°C | Temperate city, rarely exceeds 33°C |
| Chennai | 35°C | Tropical baseline |

### Creative rules
| Condition | Creative | Creative ID |
|---|---|---|
| hot (temp ≥ threshold) | Beat the heat | C1 |
| rainy (precip > 0mm) | Rainy day pick-me-up | C2 |
| normal (neither) | Refresh anytime | C3 |

### Decision engine rules
1. Check if line item has an active manual override (`override_until` > now). If yes, skip it entirely.
2. Determine condition for the city (hot / rainy / normal)
3. The creative matching that condition should be `active`, all others `paused`
4. If state needs to change, log it to transition_log with full reason string
5. Update line_items state in DB

### Reason string format (plain English, for CMO)
```
"Weather in Mumbai: 34°C (above 33°C threshold), 0mm precip → condition=hot → Beat the heat activated"
"Weather in Delhi: 29°C, 2.1mm precip → condition=rainy → Rainy day pick-me-up activated"
```

---

## Weather Fetching

### Primary: Open-Meteo (no API key)
```
https://api.open-meteo.com/v1/forecast
  ?latitude={lat}&longitude={lon}
  &current=temperature_2m,precipitation
  &timezone=Asia/Kolkata
```

### Fallback: OpenWeatherMap (needs OPENWEATHER_API_KEY env var)
```
https://api.openweathermap.org/data/2.5/weather
  ?lat={lat}&lon={lon}&appid={key}&units=metric
```

### Cache behaviour
- Cache each city's weather response with `fetched_at` timestamp
- On each cycle: if cache is fresher than 14 minutes, use it. Otherwise fetch fresh.
- If both APIs fail and cache is older than 15 minutes: pause all line items and log "Weather data unavailable — all line items paused as precaution"
- If both APIs fail but cache is under 15 minutes: use cache, show warning in dashboard

### Fetch timeout
- Hard 3-second timeout per city
- On timeout: immediately try fallback API
- Fetch all 4 cities in parallel (async)

---

## Scheduler
- Run cycle every 15 minutes using APScheduler
- Also run once immediately on app startup
- Expose POST `/api/run-now` endpoint to trigger manually

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | / | HTML dashboard |
| GET | /api/line-items | All 12 line items with current state |
| GET | /api/logs?limit=50 | Recent transitions, newest first |
| GET | /api/weather | Last fetched weather per city |
| POST | /api/run-now | Manually trigger a weather cycle |
| POST | /api/override/{item_id} | Set manual override (form: state = active/paused/auto) |

---

## Dashboard (HTML, served by FastAPI)

Single page, three panels. No React. Plain HTML + inline CSS. Keep it clean and readable.

### Panel 1 — Current State (top)
Table with columns: City | Creative | State (badge) | Temp | Precip | Condition | Reason | Override
- State badge: green pill for active, grey pill for paused
- If manual_override is set: show amber "⚠ Manual override" tag next to badge
- Show the threshold being used per city so CMO can see why a decision was made
- Override column: dropdown (Auto / Force active / Force paused), submits to `/api/override/{id}`

### Panel 2 — Recent Transitions (middle)
Table: Time | City | Creative | Change (old→new) | Reason
- Last 30 transitions
- Newest first
- Reason column shows the full plain-English reason string

### Panel 3 — System Health (bottom)
- Last successful weather check per city with timestamp
- API being used (Open-Meteo or fallback)
- Next scheduled check countdown
- Any warnings (stale cache, API failures)
- "⟳ Check Weather Now" button (calls POST /api/run-now, refreshes page)

### Header
- Title: "DynaMo — CoolSip Summer Campaign"
- Last rendered timestamp
- Refresh Now button

---

## Manual Override Logic
When CMO sets an override:
- Set `manual_override` = 'active' or 'paused'
- Set `override_until` = 24 hours from now (default)
- Set `override_reason` = "Manual override by CMO"
- Set actual `state` = override value immediately
- Log to transition_log with reason "Manual override set"

When override = 'auto':
- Clear `manual_override`, `override_until`, `override_reason`
- Log "Manual override cleared — resuming automation"
- Next scheduler cycle will re-evaluate normally

Decision engine must check `override_until > now` before applying any weather logic to a line item.

---

## Edge Cases to Handle

1. **Weather API timeout** — 3s timeout, fallback to OpenWeatherMap, then cache, then pause-all
2. **Both APIs down** — use cache if < 15 min old with dashboard warning; pause all if > 15 min old
3. **Manual override respected** — decision engine skips overridden line items entirely
4. **No state change** — if weather condition hasn't changed, don't write to transition_log (avoid noise)
5. **App restart** — DB persists state; scheduler resumes; first cycle re-evaluates all cities

---

## Run Command
```bash
uvicorn main:app --reload --port 8000
```

Dashboard at: `http://localhost:8000`
API docs at: `http://localhost:8000/docs`

---

## Important Design Decisions to Preserve

1. **"Active" in this MVP = a database flag + dashboard indicator only.** In production, state changes would trigger ad platform API calls (Google Ad Manager, The Trade Desk). That integration is intentionally out of scope.

2. **City-specific thresholds, not uniform 35°C.** The brief's 35°C is wrong for Bangalore and Delhi. Use the table above.

3. **No hysteresis for rain.** At 15-minute cycles, requiring 2 consecutive rainy readings adds a 30-minute delay. A brief dry spell toggling the state is a lower cost than missing most of a rain event.

4. **One API call per city per cycle, not per line item.** 4 calls per cycle, not 12. Cache handles this.

5. **Reason strings must be human-readable.** The CMO reads these. Not "state=1, threshold=33" but "Temperature 34°C in Mumbai, above 33°C threshold — showing iced drinks."