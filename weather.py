"""Weather fetching with Open-Meteo (primary) and OpenWeatherMap (fallback)"""
import httpx
import asyncio
import os
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple


CITY_COORDS = {
    "Mumbai":    (19.0760, 72.8777),
    "Delhi":     (28.6139, 77.2090),
    "Bangalore": (12.9716, 77.5946),
    "Chennai":   (13.0827, 80.2707),
}

# City-specific temperature thresholds
TEMP_THRESHOLDS = {
    "Mumbai": 33,     # Coastal humidity makes lower temps feel hotter
    "Delhi": 38,      # Heat-adapted population, 40°C+ summers are normal
    "Bangalore": 31,  # Temperate city, rarely exceeds 33°C
    "Chennai": 35,    # Tropical baseline
}

TIMEOUT = 3.0  # seconds


async def fetch_weather_open_meteo(city: str) -> Optional[Tuple[float, float]]:
    """
    Fetch weather from Open-Meteo (primary, no API key)
    Returns (temperature_c, precipitation_mm) or None on failure
    """
    lat, lon = CITY_COORDS[city]
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,precipitation",
        "timezone": "Asia/Kolkata"
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            current = data.get("current", {})
            temp = current.get("temperature_2m")
            precip = current.get("precipitation", 0)

            if temp is not None:
                return (float(temp), float(precip))

    except Exception as e:
        print(f"  ✗ Open-Meteo failed for {city}: {e}")

    return None


async def fetch_weather_openweathermap(city: str) -> Optional[Tuple[float, float]]:
    """
    Fetch weather from OpenWeatherMap (fallback, requires API key)
    Returns (temperature_c, precipitation_mm) or None on failure
    """
    api_key = os.environ.get("OPENWEATHER_API_KEY")
    if not api_key:
        print(f"  ✗ OpenWeatherMap: No API key set (OPENWEATHER_API_KEY env var)")
        return None

    lat, lon = CITY_COORDS[city]
    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        "lat": lat,
        "lon": lon,
        "appid": api_key,
        "units": "metric"
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            temp = data.get("main", {}).get("temp")
            # OpenWeatherMap gives rain volume in last hour (if available)
            rain = data.get("rain", {}).get("1h", 0)

            if temp is not None:
                return (float(temp), float(rain))

    except Exception as e:
        print(f"  ✗ OpenWeatherMap failed for {city}: {e}")

    return None


async def fetch_weather_for_city(city: str) -> Optional[Tuple[float, float, str]]:
    """
    Fetch weather for a city using primary API with fallback
    Returns (temperature_c, precipitation_mm, api_used) or None
    """
    # Try primary (Open-Meteo)
    result = await fetch_weather_open_meteo(city)
    if result:
        return result + ("Open-Meteo",)

    # Fallback to OpenWeatherMap
    result = await fetch_weather_openweathermap(city)
    if result:
        return result + ("OpenWeatherMap",)

    return None


def determine_condition(city: str, temp_c: float, precip_mm: float) -> str:
    """
    Determine weather condition for a city
    Returns 'hot', 'rainy', or 'normal'
    """
    threshold = TEMP_THRESHOLDS[city]

    if precip_mm > 0:
        return "rainy"
    elif temp_c >= threshold:
        return "hot"
    else:
        return "normal"


async def fetch_all_cities_weather(cache: Dict[str, Dict]) -> Dict[str, Dict]:
    """
    Fetch weather for all cities in parallel
    Uses cache if data is fresh (< 14 minutes old)
    Returns dict of {city: {temp_c, precip_mm, condition, fetched_at, api_used}}
    """
    results = {}
    cities_to_fetch = []

    # Check cache freshness
    now = datetime.utcnow()
    for city in CITY_COORDS.keys():
        if city in cache:
            cached = cache[city]
            fetched_at = datetime.fromisoformat(cached['fetched_at'])
            age_minutes = (now - fetched_at).total_seconds() / 60

            if age_minutes < 14:
                # Cache is fresh, use it
                results[city] = cached
                print(f"  ✓ {city}: Using cache ({age_minutes:.1f}m old)")
                continue

        cities_to_fetch.append(city)

    # Fetch fresh data for cities with stale/missing cache
    if cities_to_fetch:
        tasks = [fetch_weather_for_city(city) for city in cities_to_fetch]
        fetch_results = await asyncio.gather(*tasks)

        for city, result in zip(cities_to_fetch, fetch_results):
            if result:
                temp_c, precip_mm, api_used = result
                condition = determine_condition(city, temp_c, precip_mm)

                results[city] = {
                    "city": city,
                    "temp_c": temp_c,
                    "precip_mm": precip_mm,
                    "condition": condition,
                    "fetched_at": now.isoformat(),
                    "api_used": api_used
                }
                print(f"  ✓ {city}: {temp_c}°C, {precip_mm}mm → {condition} (via {api_used})")
            else:
                # Both APIs failed - use cache if available (even if stale)
                if city in cache:
                    cached = cache[city]
                    fetched_at = datetime.fromisoformat(cached['fetched_at'])
                    age_minutes = (now - fetched_at).total_seconds() / 60

                    if age_minutes < 15:
                        # Cache is under 15 minutes, use it with warning
                        results[city] = cached
                        results[city]['stale_warning'] = True
                        print(f"  ⚠ {city}: APIs failed, using stale cache ({age_minutes:.1f}m old)")
                    else:
                        # Cache too old (> 15 min), mark as unavailable
                        print(f"  ✗ {city}: APIs failed and cache too old ({age_minutes:.1f}m)")
                else:
                    print(f"  ✗ {city}: APIs failed and no cache available")

    return results
