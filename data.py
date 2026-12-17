import logging
import time

import pandas as pd
import requests

logger = logging.getLogger(__name__)

USGS_FEEDS = {
    "past_hour": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson",
    "past_day": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
    "past_week": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson",
    "past_month": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_month.geojson",
}

CACHE_SECONDS = 55
COLUMNS = [
    "time", "place", "mag", "depth_km", "lat", "lon",
    "tsunami", "sig", "url",
]

_cache = {}
_last_good_data = {}


def clear_cache():
    """Clear cached and fallback data (primarily useful in tests)."""
    _cache.clear()
    _last_good_data.clear()


def parse_geojson(payload: dict) -> pd.DataFrame:
    """Convert a USGS GeoJSON payload into a cleaned DataFrame."""
    rows = []

    for feature in payload.get("features", []):
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or []

        if len(coordinates) < 3:
            continue

        longitude, latitude, depth = coordinates[:3]
        rows.append({
            "time": properties.get("time"),
            "place": properties.get("place"),
            "mag": properties.get("mag"),
            "depth_km": depth,
            "lat": latitude,
            "lon": longitude,
            "tsunami": properties.get("tsunami", 0),
            "sig": properties.get("sig", 0),
            "url": properties.get("url"),
        })

    df = pd.DataFrame(rows, columns=COLUMNS)
    if df.empty:
        return df

    df["time"] = pd.to_datetime(
        df["time"], unit="ms", utc=True, errors="coerce"
    )

    numeric_columns = ["mag", "depth_km", "lat", "lon", "tsunami", "sig"]
    for column in numeric_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(
        subset=["time", "place", "mag", "depth_km", "lat", "lon"]
    ).copy()

    # Very small events can have negative magnitudes; cap them at zero
    # for the dashboard's magnitude scale, as described in the report.
    df["mag"] = df["mag"].clip(lower=0)
    df["tsunami"] = df["tsunami"].fillna(0).astype(int)
    df["sig"] = df["sig"].fillna(0)

    return (
        df.sort_values("time", ascending=False)
        .reset_index(drop=True)
    )


def fetch_earthquakes(window: str = "past_day", timeout: int = 10) -> pd.DataFrame:
    """Fetch a USGS feed, cache it, and fall back to the last good copy."""
    if window not in USGS_FEEDS:
        raise ValueError(f"Invalid time window: {window}")

    now = time.time()
    cached = _cache.get(window)

    if cached is not None:
        cached_at, cached_df = cached
        if now - cached_at < CACHE_SECONDS:
            return cached_df.copy()

    try:
        response = requests.get(USGS_FEEDS[window], timeout=timeout)
        response.raise_for_status()
        df = parse_geojson(response.json())

        _cache[window] = (now, df.copy())
        _last_good_data[window] = df.copy()
        logger.info("Fetched %s earthquake records for %s.", len(df), window)
        return df

    except (requests.RequestException, ValueError, TypeError) as exc:
        logger.warning("USGS feed unavailable: %s", exc)
        if window in _last_good_data:
            return _last_good_data[window].copy()
        return pd.DataFrame(columns=COLUMNS)


def filter_earthquakes(
    df: pd.DataFrame, min_magnitude: float = 0
) -> pd.DataFrame:
    """Return events at or above the selected magnitude threshold."""
    if df.empty:
        return df.copy()
    return df.loc[df["mag"] >= min_magnitude].copy()


def calculate_kpis(df: pd.DataFrame) -> dict:
    """Calculate the dashboard's headline indicators."""
    if df.empty:
        return {
            "event_count": 0,
            "max_mag": None,
            "max_place": "N/A",
            "mean_depth": None,
            "tsunami_count": 0,
        }

    maximum = df.loc[df["mag"].idxmax()]
    return {
        "event_count": int(len(df)),
        "max_mag": float(maximum["mag"]),
        "max_place": str(maximum["place"]),
        "mean_depth": round(float(df["depth_km"].mean()), 2),
        "tsunami_count": int((df["tsunami"] == 1).sum()),
    }


def hourly_activity(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate earthquake counts into hourly UTC buckets."""
    if df.empty:
        return pd.DataFrame(columns=["hour", "count"])

    hourly = (
        df.set_index("time")
        .resample("1h")
        .size()
        .reset_index(name="count")
        .rename(columns={"time": "hour"})
    )
    return hourly


def magnitude_distribution(df: pd.DataFrame) -> pd.Series:
    """Return non-missing magnitudes for the histogram."""
    if df.empty:
        return pd.Series(dtype="float64")
    return df["mag"].dropna()
