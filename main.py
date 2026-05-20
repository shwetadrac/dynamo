"""FastAPI application for DynaMo MVP"""
from fastapi import FastAPI, Request, Form, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime, timedelta, timezone
from starlette.middleware.sessions import SessionMiddleware
import database
import decision
import asyncio
import os

# IST timezone (UTC +5:30)
IST = timezone(timedelta(hours=5, minutes=30))


# Initialize FastAPI app
app = FastAPI(title="DynaMo", description="Context-aware ad campaign manager")

# Add session middleware (secret key for session encryption)
SECRET_KEY = os.environ.get("SECRET_KEY", "dynamo-mvp-secret-key-change-in-production")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)

# Authorized users
AUTHORIZED_EMAILS = [
    "shwetadracc@gmail.com",
    "satish@yoptima.com",
    "nishacas1996@gmail.com",
    "ankitapugalia07@gmail.com"
]

# Setup Jinja2 templates
templates = Jinja2Templates(directory=".")

# Scheduler for periodic weather checks
scheduler = AsyncIOScheduler()

# Track last cycle info
last_cycle_info = {
    "timestamp": None,
    "changes_made": 0,
    "status": "Not started yet"
}

# Track API usage (resets daily at midnight IST)
api_usage = {
    "calls_today": 0,
    "cost_today": 0.0,
    "last_reset_date": datetime.now(IST).date().isoformat()
}


async def scheduled_weather_check():
    """Background job that runs every 15 minutes"""
    global last_cycle_info, api_usage

    # Reset API usage if it's a new day
    today = datetime.now(IST).date().isoformat()
    if api_usage["last_reset_date"] != today:
        api_usage = {
            "calls_today": 0,
            "cost_today": 0.0,
            "last_reset_date": today
        }

    try:
        result = await decision.run_decision_cycle()
        last_cycle_info = {
            "timestamp": result['timestamp'],
            "changes_made": result['changes_made'],
            "status": "success"
        }

        # Increment API call counter (4 cities per cycle)
        api_usage["calls_today"] += 4
        # Currently both APIs are free, so cost remains $0
        # api_usage["cost_today"] += 0.0

    except Exception as e:
        print(f"❌ Error in scheduled check: {e}")
        last_cycle_info = {
            "timestamp": datetime.utcnow().isoformat(),
            "changes_made": 0,
            "status": f"error: {e}"
        }


@app.on_event("startup")
async def startup_event():
    """Initialize database and start scheduler on app startup"""
    print("\n🚀 Starting DynaMo MVP...")

    # Initialize database
    database.init_db()
    database.load_seed_data()
    print("✓ Database initialized")

    # Run initial weather check
    print("✓ Running initial weather check...")
    await scheduled_weather_check()

    # Start scheduler (every 15 minutes)
    scheduler.add_job(
        scheduled_weather_check,
        'interval',
        minutes=15,
        id='weather_check',
        replace_existing=True
    )
    scheduler.start()
    print("✓ Scheduler started (15-minute intervals)")
    print(f"✓ DynaMo is ready at http://localhost:8000\n")


@app.on_event("shutdown")
async def shutdown_event():
    """Shutdown scheduler gracefully"""
    scheduler.shutdown()


# ============================================================================
# Authentication
# ============================================================================

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Login page"""
    error = request.query_params.get('error')
    html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Login — DynaMo</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .login-container {
            background: white;
            padding: 48px;
            border-radius: 12px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            width: 100%;
            max-width: 400px;
        }
        h1 {
            font-size: 32px;
            color: #1a202c;
            margin-bottom: 8px;
        }
        .subtitle {
            color: #718096;
            font-size: 14px;
            margin-bottom: 32px;
        }
        label {
            display: block;
            font-size: 14px;
            font-weight: 600;
            color: #4a5568;
            margin-bottom: 8px;
        }
        input[type="email"] {
            width: 100%;
            padding: 12px;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 14px;
            margin-bottom: 16px;
        }
        input[type="email"]:focus {
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }
        button {
            width: 100%;
            padding: 12px;
            background: #667eea;
            color: white;
            border: none;
            border-radius: 6px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
        }
        button:hover {
            background: #5568d3;
        }
        .error {
            background: #fee;
            color: #c33;
            padding: 12px;
            border-radius: 6px;
            margin-bottom: 16px;
            font-size: 14px;
        }
    </style>
</head>
<body>
    <div class="login-container">
        <h1>DynaMo</h1>
        <div class="subtitle">CoolSip Summer Campaign</div>"""

    if error:
        html += '<div class="error">⚠️ Access denied. Only authorized emails can login.</div>'

    html += """
        <form method="POST" action="/auth/login">
            <label>Email Address</label>
            <input type="email" name="email" placeholder="you@example.com" required autofocus>
            <button type="submit">Login</button>
        </form>
    </div>
</body>
</html>
"""
    return html


@app.post("/auth/login")
async def login(request: Request, email: str = Form(...)):
    """Process login"""
    email = email.strip().lower()

    if email in AUTHORIZED_EMAILS:
        request.session['user_email'] = email
        return RedirectResponse(url="/", status_code=303)
    else:
        return RedirectResponse(url="/login?error=1", status_code=303)


@app.get("/logout")
async def logout(request: Request):
    """Logout user"""
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


def get_current_user(request: Request) -> str:
    """Get logged-in user email from session"""
    return request.session.get('user_email')


def require_auth(request: Request):
    """Check if user is authenticated, redirect to login if not"""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    return None


# ============================================================================
# API Endpoints
# ============================================================================

@app.get("/api/line-items")
async def get_line_items():
    """Get all line items with current state"""
    items = database.get_all_line_items()
    return items


@app.get("/api/logs")
async def get_logs(limit: int = 50):
    """Get recent transition logs"""
    logs = database.get_recent_logs(limit)
    return logs


@app.get("/api/weather")
async def get_weather():
    """Get current weather cache"""
    weather = database.get_weather_cache()
    return weather


@app.post("/api/run-now")
async def run_now():
    """Manually trigger a weather check cycle"""
    await scheduled_weather_check()
    return RedirectResponse(url="/?refresh=1", status_code=303)


@app.post("/api/override/{item_id}")
async def set_override(request: Request, item_id: int, state: str = Form(...)):
    """Set manual override for a line item"""
    # Check authentication
    user_email = get_current_user(request)
    if not user_email:
        return {"error": "Not authenticated"}

    reason = f"Manual override by {user_email}"

    if state == "auto":
        database.set_manual_override(item_id, None, reason=f"Override cleared by {user_email}")
    elif state in ["active", "paused"]:
        database.set_manual_override(item_id, state, reason=reason)
    else:
        return {"error": "Invalid state"}

    return {"status": "success"}


@app.get("/api/analytics")
async def get_analytics():
    """Get analytics summary"""
    analytics = database.get_analytics_summary()
    return analytics


@app.get("/api/logs/export")
async def export_logs_csv(
    city: str = None,
    creative: str = None,
    date_from: str = None,
    date_to: str = None
):
    """Export transition logs as CSV with filters (no limit)"""
    from fastapi.responses import StreamingResponse
    import csv
    import io

    # Get all logs matching filters (no limit)
    logs = database.get_recent_logs(
        limit=999999,  # Effectively no limit
        city=city,
        creative=creative,
        date_from=date_from,
        date_to=date_to
    )

    # Create CSV in memory
    output = io.StringIO()
    writer = csv.writer(output)

    # Write header
    writer.writerow([
        'Timestamp (IST)',
        'City',
        'Creative',
        'Old State',
        'New State',
        'Reason',
        'Temperature (°C)',
        'Precipitation (mm)'
    ])

    # Write data rows
    for log in logs:
        # Convert UTC to IST
        utc_time = datetime.fromisoformat(log['triggered_at'])
        ist_time = utc_time.replace(tzinfo=timezone.utc).astimezone(IST)
        timestamp_str = ist_time.strftime('%Y-%m-%d %H:%M:%S')

        writer.writerow([
            timestamp_str,
            log['city'],
            log['creative_name'],
            log['old_state'],
            log['new_state'],
            log['reason'],
            log['weather_temp'] if log['weather_temp'] else 'N/A',
            log['weather_precip'] if log['weather_precip'] else 'N/A'
        ])

    # Generate filename with filters
    filename_parts = ['dynamo_transitions']
    if city:
        filename_parts.append(city.lower().replace(' ', '_'))
    if creative:
        filename_parts.append(creative.lower().replace(' ', '_')[:15])
    if date_from or date_to:
        filename_parts.append('filtered')
    filename = '_'.join(filename_parts) + '.csv'

    # Return as downloadable CSV
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


# ============================================================================
# Dashboard (HTML)
# ============================================================================

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard"""
    # Check authentication
    auth_redirect = require_auth(request)
    if auth_redirect:
        return auth_redirect

    user_email = get_current_user(request)
    items = database.get_all_line_items()

    # Get filter parameters from query string
    city_filter = request.query_params.get('city')
    creative_filter = request.query_params.get('creative')
    date_from = request.query_params.get('date_from')
    date_to = request.query_params.get('date_to')
    page = int(request.query_params.get('page', 1))
    per_page = 10

    # Calculate offset
    offset = (page - 1) * per_page

    # Get logs for current page
    logs = database.get_recent_logs(
        limit=per_page,
        city=city_filter,
        creative=creative_filter,
        date_from=date_from,
        date_to=date_to,
        offset=offset
    )

    # Get total count for pagination
    total_logs = database.count_logs(
        city=city_filter,
        creative=creative_filter,
        date_from=date_from,
        date_to=date_to
    )
    total_pages = (total_logs + per_page - 1) // per_page  # Ceiling division
    weather_cache = database.get_weather_cache()

    # Calculate next check time
    next_check_seconds = None
    if scheduler.get_jobs():
        next_run = scheduler.get_jobs()[0].next_run_time
        if next_run:
            now = datetime.now(next_run.tzinfo)
            next_check_seconds = int((next_run - now).total_seconds())

    # Import thresholds for display
    from weather import TEMP_THRESHOLDS

    html = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>DynaMo — CoolSip Summer Campaign</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: #f5f7fa;
            padding: 20px;
            color: #2c3e50;
        }
        .container { max-width: 1400px; margin: 0 auto; }

        header {
            background: white;
            padding: 24px 32px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            margin-bottom: 24px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        h1 { font-size: 28px; color: #1a202c; }
        .subtitle { color: #718096; font-size: 14px; margin-top: 4px; }

        .refresh-btn {
            background: #3b82f6;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 600;
        }
        .refresh-btn:hover { background: #2563eb; }

        .user-info {
            display: flex;
            align-items: center;
            gap: 16px;
        }
        .user-email {
            font-size: 14px;
            color: #4a5568;
        }
        .logout-btn {
            padding: 8px 16px;
            background: #6b7280;
            color: white;
            border: none;
            border-radius: 6px;
            cursor: pointer;
            font-size: 13px;
            text-decoration: none;
            display: inline-block;
        }
        .logout-btn:hover { background: #4b5563; }

        .panel {
            background: white;
            padding: 24px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            margin-bottom: 24px;
        }
        .panel h2 {
            font-size: 18px;
            margin-bottom: 16px;
            color: #1a202c;
            border-bottom: 2px solid #e2e8f0;
            padding-bottom: 8px;
        }

        table {
            width: 100%;
            border-collapse: collapse;
        }
        th {
            background: #f7fafc;
            padding: 12px;
            text-align: left;
            font-weight: 600;
            font-size: 13px;
            color: #4a5568;
            border-bottom: 2px solid #e2e8f0;
        }
        td {
            padding: 12px;
            border-bottom: 1px solid #e2e8f0;
            font-size: 14px;
        }
        tr:hover { background: #f7fafc; }

        .badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
        }
        .badge.active {
            background: #d1fae5;
            color: #065f46;
        }
        .badge.paused {
            background: #e5e7eb;
            color: #374151;
        }
        .badge.override {
            background: #fef3c7;
            color: #92400e;
            margin-left: 8px;
        }

        .condition {
            font-weight: 600;
        }
        .condition.hot { color: #dc2626; }
        .condition.rainy { color: #2563eb; }
        .condition.normal { color: #059669; }

        select {
            padding: 6px 12px;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 13px;
            cursor: pointer;
        }

        input[type="date"], input[type="number"] {
            padding: 6px 12px;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 13px;
        }

        .filter-bar {
            display: flex;
            gap: 12px;
            margin-bottom: 16px;
            align-items: center;
            flex-wrap: wrap;
        }
        .filter-bar label {
            font-size: 13px;
            color: #4a5568;
            font-weight: 600;
        }
        .filter-group {
            display: flex;
            flex-direction: column;
            gap: 4px;
        }
        .filter-btn {
            padding: 6px 16px;
            background: #64748b;
            color: white;
            border: none;
            border-radius: 6px;
            font-size: 13px;
            cursor: pointer;
            font-weight: 600;
        }
        .filter-btn:hover {
            background: #475569;
        }
        .clear-btn {
            background: #6b7280;
        }
        .clear-btn:hover {
            background: #4b5563;
        }
        .export-btn {
            background: #10b981;
        }
        .export-btn:hover {
            background: #059669;
        }

        .pagination {
            display: flex;
            justify-content: center;
            align-items: center;
            gap: 8px;
            margin-top: 16px;
            padding-top: 16px;
            border-top: 1px solid #e2e8f0;
        }
        .pagination a, .pagination span {
            padding: 6px 12px;
            border: 1px solid #d1d5db;
            border-radius: 6px;
            font-size: 13px;
            text-decoration: none;
            color: #4a5568;
        }
        .pagination a:hover {
            background: #f7fafc;
        }
        .pagination .current {
            background: #64748b;
            color: white;
            border-color: #64748b;
            font-weight: 600;
        }
        .pagination .disabled {
            color: #cbd5e0;
            cursor: not-allowed;
        }
        .pagination-info {
            font-size: 13px;
            color: #6b7280;
        }

        .log-time { color: #6b7280; font-size: 13px; }
        .log-change {
            font-weight: 600;
            color: #3b82f6;
        }

        .health-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 16px;
            margin-bottom: 16px;
        }
        .health-item {
            padding: 16px;
            background: #f7fafc;
            border-radius: 8px;
            border-left: 4px solid #3b82f6;
        }
        .health-label {
            font-size: 12px;
            color: #6b7280;
            margin-bottom: 4px;
        }
        .health-value {
            font-size: 16px;
            font-weight: 600;
            color: #1a202c;
        }

        .warning {
            background: #fef3c7;
            border-left-color: #f59e0b;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1>DynaMo — CoolSip Summer Campaign</h1>
                <div class="subtitle">Last updated: """ + datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S IST') + """</div>
            </div>
            <div class="user-info">
                <span class="user-email">👤 """ + user_email + """</span>
                <a href="/logout" class="logout-btn">Logout</a>
                <form method="POST" action="/api/run-now" style="display: inline; margin: 0;">
                    <button type="submit" class="refresh-btn">⟳ Check Weather Now</button>
                </form>
            </div>
        </header>

        <!-- System Health Panel -->
        <div class="panel">
            <h2>System Health</h2>
            <div class="health-grid">"""

    # Last check info
    if last_cycle_info.get('timestamp'):
        # Convert UTC to IST
        utc_time = datetime.fromisoformat(last_cycle_info['timestamp'])
        ist_time = utc_time.replace(tzinfo=timezone.utc).astimezone(IST)
        last_check_time = ist_time.strftime('%I:%M %p IST')
        html += f"""
                <div class="health-item">
                    <div class="health-label">Last Weather Check</div>
                    <div class="health-value">{last_check_time}</div>
                </div>"""

    # Changes made
    html += f"""
                <div class="health-item">
                    <div class="health-label">Changes in Last Cycle</div>
                    <div class="health-value">{last_cycle_info.get('changes_made', 0)}</div>
                </div>"""

    # Next check countdown
    if next_check_seconds is not None:
        minutes = next_check_seconds // 60
        seconds = next_check_seconds % 60
        html += f"""
                <div class="health-item">
                    <div class="health-label">Next Scheduled Check</div>
                    <div class="health-value">{minutes}m {seconds}s</div>
                </div>"""

    # Status
    status_class = "" if last_cycle_info.get('status') == 'success' else "warning"
    status_text = "✅ All systems operational" if last_cycle_info.get('status') == 'success' else f"⚠️ {last_cycle_info.get('status', 'Unknown')}"
    html += f"""
                <div class="health-item {status_class}">
                    <div class="health-label">Status</div>
                    <div class="health-value">{status_text}</div>
                </div>"""

    # API Budget Used
    budget_used_class = "warning" if api_usage["cost_today"] > 40 else ""
    html += f"""
                <div class="health-item {budget_used_class}">
                    <div class="health-label">API Budget Used</div>
                    <div class="health-value">${api_usage["cost_today"]:.2f}</div>
                </div>"""

    # API Budget Remaining
    budget_remaining = 50.0 - api_usage["cost_today"]
    budget_remaining_class = "warning" if budget_remaining < 10 else ""
    html += f"""
                <div class="health-item {budget_remaining_class}">
                    <div class="health-label">API Budget Remaining</div>
                    <div class="health-value">${budget_remaining:.2f}</div>
                </div>"""

    html += """
            </div>
        </div>

        <!-- Panel 1: Current State -->
        <div class="panel" id="current-state">
            <h2>📊 Current State</h2>
            <table>
                <thead>
                    <tr>
                        <th>City</th>
                        <th>Creative</th>
                        <th>State</th>
                        <th>Temp</th>
                        <th>Condition</th>
                        <th>Threshold</th>
                        <th>Override</th>
                    </tr>
                </thead>
                <tbody>"""

    # Group items by city
    for item in items:
        city = item['city']
        creative_name = item['creative_name']
        state = item['state']

        # Get weather data for this city
        city_weather = weather_cache.get(city, {})
        temp = city_weather.get('temp_c', 'N/A')
        precip = city_weather.get('precip_mm', 'N/A')
        condition = city_weather.get('condition', 'unknown')
        threshold = TEMP_THRESHOLDS.get(city, 'N/A')

        # Format values
        temp_str = f"{temp}°C" if temp != 'N/A' else 'N/A'
        precip_str = f"{precip}mm" if precip != 'N/A' else 'N/A'
        threshold_str = f"{threshold}°C" if threshold != 'N/A' else 'N/A'

        # State badge
        state_badge_class = 'active' if state == 'active' else 'paused'
        state_badge = f'<span class="badge {state_badge_class}">{state.upper()}</span>'

        # Override badge and expiration time
        override_badge = ''
        override_until_text = ''
        if item.get('manual_override') and item.get('override_until'):
            override_badge = '<span class="badge override">⚠ Manual Override</span>'
            # Convert UTC override_until to IST
            override_utc = datetime.fromisoformat(item['override_until'])
            override_ist = override_utc.replace(tzinfo=timezone.utc).astimezone(IST)
            override_until_text = f'<div style="font-size: 11px; color: #6b7280; margin-top: 2px;">Until: {override_ist.strftime("%I:%M %p IST")}</div>'

        # Condition styling
        condition_class = condition if condition != 'unknown' else 'normal'

        html += f"""
                    <tr>
                        <td><strong>{city}</strong></td>
                        <td>{creative_name}</td>
                        <td>{state_badge}{override_badge}</td>
                        <td>{temp_str}</td>
                        <td><span class="condition {condition_class}">{condition}</span></td>
                        <td>{threshold_str}</td>
                        <td>
                            <form method="POST" action="/api/override/{item['id']}" style="display: inline;" class="override-form">
                                <select name="state"
                                        data-item-id="{item['id']}"
                                        data-city="{city}"
                                        data-creative="{creative_name}"
                                        data-current-state="{state}"
                                        class="override-select">
                                    <option value="auto" {"selected" if not item.get('manual_override') else ""}>Auto</option>
                                    <option value="active" {"selected" if item.get('manual_override') == 'active' else ""}>Force Active</option>
                                    <option value="paused" {"selected" if item.get('manual_override') == 'paused' else ""}>Force Paused</option>
                                </select>
                            </form>
                            {override_until_text}
                        </td>
                    </tr>"""

    html += """
                </tbody>
            </table>
        </div>

        <!-- Panel 2: Recent Transitions -->
        <div class="panel" id="transitions">
            <h2>📝 Recent Transitions</h2>

            <!-- Filter Bar -->
            <form method="GET" action="/#transitions" class="filter-bar">
                <div class="filter-group">
                    <label>City</label>
                    <select name="city">
                        <option value="">All Cities</option>"""

    # Add city options
    cities = ["Mumbai", "Delhi", "Bangalore", "Chennai"]
    for city in cities:
        selected = 'selected' if city_filter == city else ''
        html += f'<option value="{city}" {selected}>{city}</option>'

    html += """
                    </select>
                </div>
                <div class="filter-group">
                    <label>Creative</label>
                    <select name="creative">
                        <option value="">All Creatives</option>"""

    # Add creative options
    creatives = ["Beat the heat", "Rainy day pick-me-up", "Refresh anytime"]
    for creative in creatives:
        selected = 'selected' if creative_filter == creative else ''
        html += f'<option value="{creative}" {selected}>{creative}</option>'

    html += f"""
                    </select>
                </div>
                <div class="filter-group">
                    <label>From Date</label>
                    <input type="date" name="date_from" value="{date_from or ''}">
                </div>
                <div class="filter-group">
                    <label>To Date</label>
                    <input type="date" name="date_to" value="{date_to or ''}">
                </div>
                <div class="filter-group" style="justify-content: flex-end;">
                    <label>&nbsp;</label>
                    <div style="display: flex; gap: 8px;">
                        <button type="submit" class="filter-btn">Apply Filters</button>
                        <a href="/#transitions" class="filter-btn clear-btn" style="text-decoration: none; display: inline-flex; align-items: center;">Clear</a>
                        <button type="button" onclick="exportCSV()" class="filter-btn export-btn" title="Export filtered data to CSV">⬇ CSV</button>
                    </div>
                </div>
            </form>

            <table>
                <thead>
                    <tr>
                        <th>Time</th>
                        <th>City</th>
                        <th>Creative</th>
                        <th>Change</th>
                        <th>Reason</th>
                    </tr>
                </thead>
                <tbody>"""

    if logs:
        for log in logs:
            # Convert UTC to IST
            utc_time = datetime.fromisoformat(log['triggered_at'])
            ist_time = utc_time.replace(tzinfo=timezone.utc).astimezone(IST)
            time_str = ist_time.strftime('%H:%M:%S')
            change = f"{log['old_state']} → {log['new_state']}"

            html += f"""
                    <tr>
                        <td class="log-time">{time_str}</td>
                        <td>{log['city']}</td>
                        <td>{log['creative_name']}</td>
                        <td class="log-change">{change}</td>
                        <td>{log['reason']}</td>
                    </tr>"""
    else:
        # Show appropriate message based on whether filters are applied
        if city_filter or creative_filter or date_from or date_to:
            html += """
                    <tr>
                        <td colspan="5" style="text-align: center; color: #9ca3af; padding: 24px;">
                            No transitions found matching your filters
                        </td>
                    </tr>"""
        else:
            html += """
                    <tr>
                        <td colspan="5" style="text-align: center; color: #9ca3af; padding: 24px;">
                            No transitions yet
                        </td>
                    </tr>"""

    html += """
                </tbody>
            </table>"""

    # Add pagination controls
    if total_pages > 1:
        # Build query string for pagination links
        query_params = []
        if city_filter:
            query_params.append(f'city={city_filter}')
        if creative_filter:
            query_params.append(f'creative={creative_filter}')
        if date_from:
            query_params.append(f'date_from={date_from}')
        if date_to:
            query_params.append(f'date_to={date_to}')
        base_query = '&'.join(query_params)

        html += '<div class="pagination">'

        # Previous button
        if page > 1:
            prev_query = f'?page={page-1}&{base_query}#transitions' if base_query else f'?page={page-1}#transitions'
            html += f'<a href="{prev_query}">← Previous</a>'
        else:
            html += '<span class="disabled">← Previous</span>'

        # Page numbers (show current and 2 on each side)
        start_page = max(1, page - 2)
        end_page = min(total_pages, page + 2)

        if start_page > 1:
            first_query = f'?page=1&{base_query}#transitions' if base_query else '?page=1#transitions'
            html += f'<a href="{first_query}">1</a>'
            if start_page > 2:
                html += '<span>...</span>'

        for p in range(start_page, end_page + 1):
            page_query = f'?page={p}&{base_query}#transitions' if base_query else f'?page={p}#transitions'
            if p == page:
                html += f'<span class="current">{p}</span>'
            else:
                html += f'<a href="{page_query}">{p}</a>'

        if end_page < total_pages:
            if end_page < total_pages - 1:
                html += '<span>...</span>'
            last_query = f'?page={total_pages}&{base_query}#transitions' if base_query else f'?page={total_pages}#transitions'
            html += f'<a href="{last_query}">{total_pages}</a>'

        # Next button
        if page < total_pages:
            next_query = f'?page={page+1}&{base_query}#transitions' if base_query else f'?page={page+1}#transitions'
            html += f'<a href="{next_query}">Next →</a>'
        else:
            html += '<span class="disabled">Next →</span>'

        html += '</div>'

    html += """
        </div>
    </div>

    <script>
        // Auto-reload page after POST to show updated data
        if (window.location.search.includes('refresh=1')) {
            setTimeout(() => {
                window.location.href = '/';
            }, 500);
        }

        // Confirmation dialog for manual override
        document.querySelectorAll('.override-select').forEach(select => {
            select.addEventListener('change', async function(e) {
                const newState = this.value;
                const city = this.dataset.city;
                const creative = this.dataset.creative;
                const itemId = this.dataset.itemId;
                const currentState = this.dataset.currentState;

                // If forcing active, check what else is active in same city
                if (newState === 'active') {
                    try {
                        const response = await fetch('/api/line-items');
                        const lineItems = await response.json();

                        // Find other active items in same city
                        const otherActive = lineItems.filter(item =>
                            item.city === city &&
                            item.id != itemId &&
                            item.state === 'active'
                        );

                        if (otherActive.length > 0) {
                            // Check if any of the others have manual override
                            const creativesWithOverride = otherActive.filter(item => item.manual_override);
                            const creativesToPause = otherActive.map(item => item.creative_name).join(', ');

                            let message = `⚠️ Only one creative can be active per city.\\n\\n`;
                            message += `Activating "${creative}" in ${city} will:\\n`;
                            message += `  • Set "${creative}" to ACTIVE\\n`;
                            message += `  • Set "${creativesToPause}" to PAUSED\\n`;

                            if (creativesWithOverride.length > 0) {
                                const overrideNames = creativesWithOverride.map(item => item.creative_name).join(', ');
                                message += `  • Remove existing overrides from "${overrideNames}"\\n`;
                            }

                            message += `\\nContinue?`;

                            const confirmed = confirm(message);

                            if (!confirmed) {
                                // Revert selection
                                this.value = currentState === 'active' ? 'active' : (this.closest('tr').querySelector('.badge.override') ? this.dataset.manualOverride : 'auto');
                                return;
                            }
                        }
                    } catch (error) {
                        console.error('Error fetching line items:', error);
                    }
                }

                // Submit the form
                const form = this.closest('form');
                e.preventDefault();
                fetch(form.action, {
                    method: 'POST',
                    body: new FormData(form)
                }).then(() => {
                    // Force reload with cache bust to show updated data
                    window.location.href = '/?_=' + Date.now() + '#current-state';
                });
            });
        });

        // Export CSV function
        function exportCSV() {
            const params = new URLSearchParams(window.location.search);
            const exportParams = new URLSearchParams();

            // Copy filter parameters
            if (params.get('city')) exportParams.set('city', params.get('city'));
            if (params.get('creative')) exportParams.set('creative', params.get('creative'));
            if (params.get('date_from')) exportParams.set('date_from', params.get('date_from'));
            if (params.get('date_to')) exportParams.set('date_to', params.get('date_to'));

            // Trigger download
            window.location.href = '/api/logs/export?' + exportParams.toString();
        }
    </script>
</body>
</html>
"""

    return html


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
