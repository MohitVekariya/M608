import pandas as pd

from src.data import (
    calculate_kpis,
    clear_cache,
    filter_earthquakes,
    hourly_activity,
    parse_geojson,
)


def sample_payload():
    return {
        "features": [
            {
                "properties": {
                    "time": 1735689600000,
                    "place": "10 km NE of Example City",
                    "mag": 4.5,
                    "tsunami": 0,
                    "sig": 310,
                    "url": "https://earthquake.usgs.gov/example",
                },
                "geometry": {"coordinates": [70.0, 30.0, 15.0]},
            },
            {
                "properties": {
                    "time": 1735693200000,
                    "place": "5 km SW of Example Town",
                    "mag": 6.2,
                    "tsunami": 1,
                    "sig": 600,
                    "url": "https://earthquake.usgs.gov/example2",
                },
                "geometry": {"coordinates": [71.0, 31.0, 10.0]},
            },
        ]
    }


def test_parse_geojson():
    df = parse_geojson(sample_payload())
    assert len(df) == 2
    assert "mag" in df.columns
    assert pd.api.types.is_datetime64_any_dtype(df["time"])
    assert str(df["time"].dt.tz) == "UTC"


def test_calculate_kpis():
    df = parse_geojson(sample_payload())
    kpis = calculate_kpis(df)
    assert kpis["event_count"] == 2
    assert kpis["max_mag"] == 6.2
    assert kpis["tsunami_count"] == 1
    assert kpis["mean_depth"] == 12.5


def test_filter_earthquakes():
    df = parse_geojson(sample_payload())
    filtered = filter_earthquakes(df, min_magnitude=5.0)
    assert len(filtered) == 1
    assert filtered.iloc[0]["mag"] == 6.2


def test_empty_data():
    df = parse_geojson({"features": []})
    assert df.empty
    kpis = calculate_kpis(df)
    assert kpis["event_count"] == 0
    assert kpis["max_mag"] is None
    assert kpis["tsunami_count"] == 0


def test_hourly_activity():
    df = parse_geojson(sample_payload())
    hourly = hourly_activity(df)
    assert not hourly.empty
    assert "hour" in hourly.columns
    assert "count" in hourly.columns
    assert hourly["count"].sum() == 2


def test_clear_cache():
    clear_cache()
    from src.data import _cache, _last_good_data
    assert _cache == {}
    assert _last_good_data == {}
