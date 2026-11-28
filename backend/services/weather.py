"""Optional: today's weather from Open-Meteo (free, no key). Only the city name you set is sent."""
from __future__ import annotations

import time

import httpx

_cache: dict[str, tuple[float, dict | None]] = {}


def today(city: str) -> dict | None:
    city = (city or "").strip()
    if not city:
        return None
    hit = _cache.get(city.lower())
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    result = None
    try:
        g = httpx.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1},
                      timeout=8).json()
        if g.get("results"):
            loc = g["results"][0]
            f = httpx.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto", "forecast_days": 1,
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            }, timeout=8).json()["daily"]
            result = {"place": f'{loc["name"]}, {loc.get("country", "")}'.strip(", "),
                      "max_c": f["temperature_2m_max"][0], "min_c": f["temperature_2m_min"][0],
                      "rain_chance": f["precipitation_probability_max"][0]}
    except Exception:  # noqa: BLE001 - weather is a nice-to-have, never block a recommendation
        result = None
    _cache[city.lower()] = (time.time(), result)
    return result


def describe(w: dict | None) -> str:
    if not w:
        return "unknown (use the user's context)"
    return f'{w["place"]}: {w["min_c"]:.0f}-{w["max_c"]:.0f}°C, {w.get("rain_chance") or 0}% chance of rain'
