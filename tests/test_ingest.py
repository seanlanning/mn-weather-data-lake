import json
from datetime import datetime, timezone

import boto3
import pytest

from tests.conftest import load

NOW = datetime(2026, 11, 25, 14, 0, 5, tzinfo=timezone.utc)


def open_meteo_payload(n):
    # Open-Meteo returns a list when several coordinates are requested.
    return [{"latitude": 45.0, "longitude": -93.0, "current": {
        "time": "2026-11-25T14:00", "interval": 900, "temperature_2m": 20.5 - i,
        "apparent_temperature": 9.1 - i, "wind_speed_10m": 12.3, "wind_gusts_10m": 25.0,
        "precipitation": 0.0, "snowfall": 0.1, "weather_code": 71}} for i in range(n)]


NWS_PAYLOAD = {"features": [{"properties": {
    "id": "urn:oid:2.49.0.1.840.0.abc", "event": "Winter Weather Advisory", "severity": "Moderate",
    "urgency": "Expected", "certainty": "Likely", "headline": "Winter Weather Advisory issued...",
    "areaDesc": "Hennepin; Ramsey", "sent": "2026-11-25T08:00:00-06:00",
    "effective": "2026-11-25T08:00:00-06:00", "expires": "2026-11-26T06:00:00-06:00"}}]}


@pytest.fixture()
def ingest(aws, monkeypatch):
    mod = load("ingest")
    mod.s3 = boto3.client("s3")              # bind to the moto mock

    def fake_get_json(url, headers=None, timeout=20):
        if "open-meteo" in url:
            return open_meteo_payload(len(mod.CITIES))
        if "weather.gov" in url:
            assert headers["Accept"] == "application/geo+json"
            return NWS_PAYLOAD
        raise AssertionError(url)

    monkeypatch.setattr(mod, "_get_json", fake_get_json)
    return mod


def read_ndjson(key):
    body = boto3.client("s3").get_object(Bucket="test-lake", Key=key)["Body"].read().decode()
    return [json.loads(line) for line in body.splitlines()]


def test_writes_partitioned_ndjson(ingest):
    out = ingest.handler(now=NOW)
    assert out == {"written": {"weather": 10, "alerts": 1}, "errors": {}}

    weather = read_ndjson("raw/weather/dt=2026-11-25/140005.json")
    assert len(weather) == 10
    assert weather[0]["city"] == "Minneapolis"
    assert weather[0]["observed_at"] == "2026-11-25T14:00:00Z"     # parseable by from_iso8601_timestamp
    assert weather[0]["temperature_f"] == 20.5 and weather[0]["weather_code"] == 71

    [alert] = read_ndjson("raw/alerts/dt=2026-11-25/140005.json")
    assert alert["event"] == "Winter Weather Advisory" and alert["area_desc"] == "Hennepin; Ramsey"


def test_one_source_down_still_writes_the_other(ingest, monkeypatch):
    real = ingest._get_json

    def flaky(url, headers=None, timeout=20):
        if "weather.gov" in url:
            raise TimeoutError("NWS down")
        return real(url, headers, timeout)

    monkeypatch.setattr(ingest, "_get_json", flaky)
    out = ingest.handler(now=NOW)
    assert out["written"] == {"weather": 10} and "alerts" in out["errors"]


def test_all_sources_down_raises_so_the_alarm_fires(ingest, monkeypatch):
    monkeypatch.setattr(ingest, "_get_json", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    with pytest.raises(RuntimeError, match="all sources failed"):
        ingest.handler(now=NOW)


def test_no_alerts_writes_no_empty_file(ingest, monkeypatch):
    real = ingest._get_json
    monkeypatch.setattr(ingest, "_get_json",
                        lambda url, headers=None, timeout=20: {"features": []} if "weather.gov" in url else real(url, headers, timeout))
    ingest.handler(now=NOW)
    keys = [o["Key"] for o in boto3.client("s3").list_objects_v2(Bucket="test-lake").get("Contents", [])]
    assert keys == ["raw/weather/dt=2026-11-25/140005.json"]
