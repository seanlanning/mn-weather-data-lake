"""Daily compaction Lambda: raw JSON -> curated, typed, deduplicated Parquet.

Runs Athena INSERT INTO ... SELECT for one day (yesterday by default, or
{"date": "YYYY-MM-DD"} to backfill). The day's curated folder is deleted
first, so re-running the same day replaces it instead of duplicating it.

Why: hundreds of small JSON files are slow and expensive to query. One
columnar, compressed Parquet set per day makes Athena scan far less data.
"""

import os
import re
import time
from datetime import datetime, timedelta, timezone

import boto3

LAKE_BUCKET = os.environ.get("LAKE_BUCKET", "")
GLUE_DATABASE = os.environ.get("GLUE_DATABASE", "mn_weather")
WORKGROUP = os.environ.get("ATHENA_WORKGROUP", "mn_weather")

s3 = boto3.client("s3")
athena = boto3.client("athena")


def ts(col):
    """ISO-8601 string with any UTC offset -> plain UTC timestamp (Parquet/Hive can't store zones)."""
    return f"CAST(at_timezone(from_iso8601_timestamp({col}), 'UTC') AS timestamp)"


def build_sql(source, db, day):
    return {
    "weather": f"""
INSERT INTO {db}.curated_weather
SELECT
    city,
    latitude,
    longitude,
    {ts('observed_at')} AS observed_at,
    temperature_f,
    feels_like_f,
    wind_mph,
    wind_gust_mph,
    precipitation_in,
    snowfall_in,
    weather_code,
    {ts('ingested_at')} AS ingested_at,
    dt
FROM (
    SELECT *,
           row_number() OVER (PARTITION BY city, observed_at ORDER BY ingested_at DESC) AS rn
    FROM {db}.raw_weather
    WHERE dt = '{day}' AND observed_at IS NOT NULL
)
WHERE rn = 1
""",
    # The same alert shows up every hour while it's active: keep one row per alert.
    "alerts": f"""
INSERT INTO {db}.curated_alerts
SELECT
    alert_id,
    event,
    severity,
    urgency,
    certainty,
    headline,
    area_desc,
    {ts('sent')} AS sent,
    {ts('effective')} AS effective,
    {ts('expires')} AS expires,
    {ts('ingested_at')} AS last_seen_at,
    dt
FROM (
    SELECT *,
           row_number() OVER (PARTITION BY alert_id ORDER BY ingested_at DESC) AS rn
    FROM {db}.raw_alerts
    WHERE dt = '{day}' AND alert_id IS NOT NULL
)
WHERE rn = 1
""",
    }[source]


def target_day(event, now=None):
    day = (event or {}).get("date")
    if day:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError(f"bad date {day!r}, expected YYYY-MM-DD")
        return day
    now = now or datetime.now(timezone.utc)
    return (now - timedelta(days=1)).strftime("%Y-%m-%d")


def delete_prefix(bucket, prefix):
    paginator = s3.get_paginator("list_objects_v2")
    deleted = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": keys})
            deleted += len(keys)
    return deleted


def drop_partition(table, day):
    """Remove the catalog entry too, so INSERT INTO can re-add it cleanly."""
    run_query(f"ALTER TABLE {GLUE_DATABASE}.{table} DROP IF EXISTS PARTITION (dt = '{day}')")


def run_query(sql, poll=2, max_wait=280):
    qid = athena.start_query_execution(QueryString=sql, WorkGroup=WORKGROUP)["QueryExecutionId"]
    waited = 0
    while waited < max_wait:
        q = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = q["Status"]["State"]
        if state == "SUCCEEDED":
            return q.get("Statistics", {})
        if state in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Athena {state}: {q['Status'].get('StateChangeReason')}\n{sql}")
        time.sleep(poll)
        waited += poll
    raise TimeoutError(f"Athena query {qid} still running after {max_wait}s")


def handler(event=None, context=None):
    day = target_day(event)
    out = {}
    for source in ("weather", "alerts"):
        table = f"curated_{source}"
        removed = delete_prefix(LAKE_BUCKET, f"curated/{source}/dt={day}/")
        drop_partition(table, day)
        stats = run_query(build_sql(source, GLUE_DATABASE, day))
        out[source] = {"replaced_files": removed, "bytes_scanned": stats.get("DataScannedInBytes")}
    print({"day": day, **out})
    return {"day": day, **out}
