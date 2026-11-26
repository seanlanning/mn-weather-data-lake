from datetime import datetime, timezone

import boto3
import pytest

from tests.conftest import load


@pytest.fixture()
def compact(aws, monkeypatch):
    mod = load("compact")
    mod.s3 = boto3.client("s3")
    queries = []
    monkeypatch.setattr(mod, "run_query", lambda sql, **k: queries.append(sql) or {"DataScannedInBytes": 123})
    mod.queries = queries
    return mod


def test_defaults_to_yesterday_utc(compact):
    assert compact.target_day({}, now=datetime(2026, 11, 25, 6, 30, tzinfo=timezone.utc)) == "2026-11-24"
    assert compact.target_day({"date": "2026-11-01"}) == "2026-11-01"


def test_rejects_sql_injection_in_date(compact):
    with pytest.raises(ValueError):
        compact.target_day({"date": "2026-11-01'; DROP TABLE x; --"})


def test_rerun_replaces_the_day_instead_of_duplicating(compact):
    s3 = boto3.client("s3")
    s3.put_object(Bucket="test-lake", Key="curated/weather/dt=2026-11-24/old.parquet", Body=b"x")
    s3.put_object(Bucket="test-lake", Key="curated/weather/dt=2026-11-23/keep.parquet", Body=b"x")

    out = compact.handler({"date": "2026-11-24"})

    keys = [o["Key"] for o in s3.list_objects_v2(Bucket="test-lake")["Contents"]]
    assert keys == ["curated/weather/dt=2026-11-23/keep.parquet"]       # only the target day was cleared
    assert out["weather"]["replaced_files"] == 1
    # for each source: drop partition, then insert
    assert [q.split()[0] for q in compact.queries] == ["ALTER", "INSERT", "ALTER", "INSERT"]
    assert "WHERE dt = '2026-11-24'" in compact.queries[1]


def test_sql_converts_timestamps_to_utc_and_dedupes(compact):
    sql = compact.build_sql("alerts", "mn_weather", "2026-11-24")
    assert "PARTITION BY alert_id" in sql and "rn = 1" in sql
    assert "at_timezone(from_iso8601_timestamp(sent), 'UTC')" in sql
