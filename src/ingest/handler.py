"""Hourly ingest Lambda: pulls live Minnesota weather + NWS alerts into S3.

Writes newline-delimited JSON to Hive-style partitions:
    s3://<lake>/raw/weather/dt=YYYY-MM-DD/<HHMMSS>.json
    s3://<lake>/raw/alerts/dt=YYYY-MM-DD/<HHMMSS>.json

Standard library only (urllib), so the deployment zip has no dependencies.
If one source fails the other is still written; the function only errors
(which triggers the CloudWatch alarm) when every source fails.
"""

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import boto3

LAKE_BUCKET = os.environ.get("LAKE_BUCKET", "")
USER_AGENT = os.environ.get("USER_AGENT", "mn-weather-data-lake (github.com/seanlanning)")

CITIES = [
    ("Minneapolis", 44.9778, -93.2650),
    ("St. Paul", 44.9537, -93.0900),
    ("Lakeville", 44.6497, -93.2427),
    ("Rochester", 44.0121, -92.4802),
    ("Mankato", 44.1636, -93.9994),
    ("St. Cloud", 45.5579, -94.1632),
    ("Duluth", 46.7867, -92.1005),
    ("Moorhead", 46.8738, -96.7678),
    ("Bemidji", 47.4736, -94.8803),
    ("International Falls", 48.6011, -93.4105),
]

WEATHER_FIELDS = {
    "temperature_2m": "temperature_f",
    "apparent_temperature": "feels_like_f",
    "wind_speed_10m": "wind_mph",
    "wind_gusts_10m": "wind_gust_mph",
    "precipitation": "precipitation_in",
    "snowfall": "snowfall_in",
    "weather_code": "weather_code",
}

s3 = boto3.client("s3")


def _get_json(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def fetch_weather(now):
    """Open-Meteo: current conditions for every city in one request."""
    params = {
        "latitude": ",".join(str(c[1]) for c in CITIES),
        "longitude": ",".join(str(c[2]) for c in CITIES),
        "current": ",".join(WEATHER_FIELDS),
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
    }
    data = _get_json("https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params))
    data = data if isinstance(data, list) else [data]      # one location returns an object
    rows = []
    for (city, lat, lon), loc in zip(CITIES, data):
        cur = loc.get("current", {})
        row = {"city": city, "latitude": lat, "longitude": lon,
               "observed_at": cur.get("time") and cur["time"] + ":00Z",
               "ingested_at": now.isoformat()}
        row.update({out: cur.get(src) for src, out in WEATHER_FIELDS.items()})
        rows.append(row)
    return rows


def fetch_alerts(now):
    """National Weather Service: every active alert for Minnesota."""
    data = _get_json("https://api.weather.gov/alerts/active?area=MN",
                     headers={"Accept": "application/geo+json"})
    rows = []
    for f in data.get("features", []):
        p = f.get("properties", {})
        rows.append({
            "alert_id": p.get("id"),
            "event": p.get("event"),
            "severity": p.get("severity"),
            "urgency": p.get("urgency"),
            "certainty": p.get("certainty"),
            "headline": p.get("headline"),
            "area_desc": p.get("areaDesc"),
            "sent": p.get("sent"),
            "effective": p.get("effective"),
            "expires": p.get("expires"),
            "ingested_at": now.isoformat(),
        })
    return rows


def object_key(source, now):
    return f"raw/{source}/dt={now:%Y-%m-%d}/{now:%H%M%S}.json"


def write_ndjson(bucket, key, rows):
    body = "\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n"
    s3.put_object(Bucket=bucket, Key=key, Body=body.encode(), ContentType="application/x-ndjson")


def handler(event=None, context=None, now=None):
    now = now or datetime.now(timezone.utc)
    result, errors = {}, {}
    for source, fetch in (("weather", fetch_weather), ("alerts", fetch_alerts)):
        try:
            rows = fetch(now)
            if rows:
                write_ndjson(LAKE_BUCKET, object_key(source, now), rows)
            result[source] = len(rows)
        except Exception as e:                  # keep going: one bad source shouldn't block the other
            errors[source] = repr(e)
    print(json.dumps({"written": result, "errors": errors}))
    if errors and not result:
        raise RuntimeError(f"all sources failed: {errors}")
    return {"written": result, "errors": errors}
