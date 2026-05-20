"""Decision engine for DynaMo - determines which line items should be active"""
from datetime import datetime
from typing import Dict, List
import database
import weather


# Creative ID to condition mapping
CREATIVE_RULES = {
    "C1": "hot",       # Beat the heat
    "C2": "rainy",     # Rainy day pick-me-up
    "C3": "normal",    # Refresh anytime
}


def is_override_active(item: Dict) -> bool:
    """Check if manual override is currently active for this line item"""
    if not item.get('manual_override'):
        return False

    override_until = item.get('override_until')
    if not override_until:
        return False

    # Check if override has expired
    try:
        expiry = datetime.fromisoformat(override_until)
        now = datetime.utcnow()
        return now < expiry
    except:
        return False


def build_reason_string(city: str, temp: float, precip: float, condition: str, creative_name: str, activating: bool) -> str:
    """Build human-readable reason string for CMO"""
    threshold = weather.TEMP_THRESHOLDS[city]

    action = "activated" if activating else "paused"

    # Build weather description
    if condition == "hot":
        weather_desc = f"{temp}°C (above {threshold}°C threshold), {precip}mm precip"
    elif condition == "rainy":
        weather_desc = f"{temp}°C, {precip}mm precip (raining)"
    else:
        weather_desc = f"{temp}°C (below {threshold}°C threshold), {precip}mm precip"

    # Build full reason
    reason = f"Weather in {city}: {weather_desc} → condition={condition} → {creative_name} {action}"

    return reason


async def run_decision_cycle() -> Dict:
    """
    Main decision cycle:
    1. Fetch weather for all cities
    2. For each city, determine which creative should be active
    3. Update line items and log transitions
    4. Handle edge cases (cache staleness, API failures, manual overrides)
    """
    print("\n" + "="*60)
    print(f"🌤  Running decision cycle at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}")
    print("="*60)

    # Get current weather cache
    cache = database.get_weather_cache()

    # Fetch weather for all cities (uses cache if fresh)
    print("\n📡 Fetching weather...")
    weather_data = await weather.fetch_all_cities_weather(cache)

    # Update weather cache in database
    for city, data in weather_data.items():
        database.update_weather_cache(
            city,
            data['temp_c'],
            data['precip_mm'],
            data['condition']
        )

    # Check if we have weather data for all cities
    all_cities = set(weather.CITY_COORDS.keys())
    available_cities = set(weather_data.keys())
    missing_cities = all_cities - available_cities

    if missing_cities:
        print(f"\n⚠️  WARNING: No weather data available for: {', '.join(missing_cities)}")
        print("   These cities' line items will be paused as a precaution.")

    # Get all line items
    items = database.get_all_line_items()

    print("\n🎯 Evaluating line items...")
    changes_made = 0
    overrides_skipped = 0
    no_weather_paused = 0

    for item in items:
        city = item['city']
        creative_id = item['creative_id']
        creative_name = item['creative_name']
        current_state = item['state']

        # Check manual override first
        if is_override_active(item):
            overrides_skipped += 1
            print(f"  🔒 Skipping {city} - {creative_name} (manual override active)")
            continue

        # Check if we have weather data for this city
        if city not in weather_data:
            # No weather data - pause as precaution
            if current_state == 'active':
                reason = f"Weather data unavailable for {city} — pausing as precaution"
                changed = database.update_line_item_state(
                    item['id'],
                    'paused',
                    reason,
                    None,
                    None
                )
                if changed:
                    no_weather_paused += 1
                    print(f"  ⏸  {city} - {creative_name}: {current_state} → paused (no weather data)")
            continue

        # Get weather condition for this city
        city_weather = weather_data[city]
        condition = city_weather['condition']
        temp = city_weather['temp_c']
        precip = city_weather['precip_mm']

        # Determine what this creative should be doing
        target_condition = CREATIVE_RULES.get(creative_id)

        if not target_condition:
            print(f"  ⚠️  Unknown creative_id {creative_id}, skipping")
            continue

        # Should this line item be active?
        should_be_active = (condition == target_condition)
        new_state = 'active' if should_be_active else 'paused'

        # Build reason string
        reason = build_reason_string(city, temp, precip, condition, creative_name, should_be_active)

        # Update if state changed
        changed = database.update_line_item_state(
            item['id'],
            new_state,
            reason,
            temp,
            precip
        )

        if changed:
            changes_made += 1
            icon = "▶️ " if new_state == 'active' else "⏸  "
            print(f"  {icon} {city} - {creative_name}: {current_state} → {new_state}")

    # Summary
    print("\n" + "-"*60)
    print(f"✅ Decision cycle complete:")
    print(f"   • {changes_made} state change(s) made")
    print(f"   • {overrides_skipped} line item(s) skipped (manual override)")
    if no_weather_paused > 0:
        print(f"   • {no_weather_paused} line item(s) paused (no weather data)")
    print(f"   • {len(items)} total line items evaluated")
    print("="*60 + "\n")

    return {
        "success": True,
        "changes_made": changes_made,
        "overrides_skipped": overrides_skipped,
        "no_weather_paused": no_weather_paused,
        "weather_data": weather_data,
        "timestamp": datetime.utcnow().isoformat()
    }
