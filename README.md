# Minnesota Weather Data Lake on AWS (Serverless + Terraform)

![CI](https://github.com/seanlanning/mn-weather-data-lake/actions/workflows/ci.yml/badge.svg)

A fully serverless data lake on AWS, built entirely with **Terraform**, that collects **live Minnesota weather and National Weather Service alerts** every hour and makes them queryable with SQL in **Amazon Athena**.

- Pulls current conditions for 10 Minnesota cities, from the Twin Cities to International Falls
- Captures every active NWS alert for Minnesota (winter storm warnings, wind chill advisories and so on)
- Lands raw JSON in S3, then compacts it daily into deduplicated, typed **Parquet**
- No servers to manage, and it costs **well under $1/month** with a budget alarm as a guard

## Architecture

```mermaid
flowchart LR
    EB1[EventBridge<br/>hourly] --> L1[Lambda<br/>ingest]
    OM[Open-Meteo API] --> L1
    NWS[NWS Alerts API] --> L1
    L1 -->|NDJSON| RAW[(S3 raw/<br/>dt=YYYY-MM-DD)]
    EB2[EventBridge<br/>daily 06:30 UTC] --> L2[Lambda<br/>compact]
    RAW --> L2
    L2 -->|Athena INSERT INTO| CUR[(S3 curated/<br/>Parquet)]
    RAW & CUR --> GLUE[Glue Data Catalog]
    GLUE --> ATH[Athena SQL]
    L1 & L2 -.errors.-> CW[CloudWatch alarm] --> SNS[SNS email]
```

**Stack:** AWS Lambda (Python 3.13) · S3 · Glue Data Catalog · Athena · EventBridge · CloudWatch · SNS · AWS Budgets · **Terraform** · GitHub Actions

## Data engineering highlights

| | |
|---|---|
| **Infrastructure as code** | Every resource (39 of them) is defined in Terraform. `terraform apply` builds it all, and `terraform destroy` removes it all. |
| **Medallion-style lake** | `raw/` holds JSON exactly as fetched. `curated/` holds typed, deduplicated, columnar Parquet. |
| **Hive partitioning** | Data is laid out by `dt=YYYY-MM-DD`, so queries only read the days they need. |
| **Partition projection** | Raw tables compute their partitions from a template, so new days are queryable instantly without a Glue crawler (no crawler cost or delay). |
| **Compaction** | 24 small JSON files per day become one Parquet set, so Athena scans much less data. Most queries go to `curated_*`. |
| **Idempotent reruns** | Compaction deletes the day's output and drops its partition before inserting, so rerunning a day replaces it instead of duplicating it. Backfill any day with `{"date": "YYYY-MM-DD"}`. |
| **Deduplication** | An NWS alert appears every hour while it's active; curated keeps one row per alert (`row_number() over (partition by alert_id ...)`). |
| **Timezone-safe** | NWS timestamps carry local offsets (`-06:00`) and Open-Meteo returns UTC. Everything is normalized to UTC in curated. |
| **Least-privilege IAM** | The ingest Lambda can only `PutObject` under `raw/`. The compact Lambda can only write `curated/`. |
| **Fault tolerance** | If one API is down the other still lands. If both fail, the Lambda errors, a CloudWatch alarm fires and you get an email. |
| **Cost guards** | Budget alerts at 80% (actual) and 100% (forecast) of $5/month, a 1 GB per-query Athena scan cap, raw data expiring after 90 days, and Athena results after 7 days. |

## Tables

| Table | Format | Grain |
|---|---|---|
| `raw_weather` | JSON | one reading per city per hourly run |
| `raw_alerts` | JSON | one row per active alert per hourly run |
| `curated_weather` | Parquet | one reading per city per observation time (deduplicated) |
| `curated_alerts` | Parquet | one row per alert per day (deduplicated) |

Saved queries (in Athena under **Saved queries**): latest conditions, daily highs and lows per city, the International Falls vs. Minneapolis temperature gap, alerts by type, and a data-quality check that every hourly run landed.

## Deploy it

**You need:** a free [AWS account](https://aws.amazon.com/free/), the [AWS CLI](https://aws.amazon.com/cli/) and [Terraform](https://developer.hashicorp.com/terraform/install).

```bash
git clone https://github.com/seanlanning/mn-weather-data-lake.git
cd mn-weather-data-lake/terraform

aws configure                 # access keys for an IAM user in your account
cp terraform.tfvars.example terraform.tfvars    # put your email in it

terraform init
terraform plan                # review the 39 resources
terraform apply
```

Then:

1. **Confirm the SNS email** AWS sends you, so failure alerts reach you.
2. Kick off the first run right away instead of waiting for the hour:
   ```bash
   aws lambda invoke --function-name mn-weather-ingest out.json && cat out.json
   ```
3. Open **Athena** → workgroup **`mn_weather`** → run:
   ```sql
   SELECT city, temperature_f, feels_like_f, wind_mph, observed_at
   FROM mn_weather.raw_weather
   ORDER BY ingested_at DESC
   LIMIT 20;
   ```
4. The next morning, compaction fills `curated_weather` and `curated_alerts`. To compact today's data immediately:
   ```bash
   aws lambda invoke --function-name mn-weather-compact \
     --cli-binary-format raw-in-base64-out \
     --payload '{"date":"2026-11-25"}' out.json
   ```

**Tear it all down:** `terraform destroy`

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q tests
```

- **Lambda tests** run against a mocked AWS (moto): partition paths, NDJSON format, partial-outage behavior, rejecting a malformed backfill date (SQL-injection guard), and that rerunning compaction replaces only the target day.
- **CI** runs the tests plus `terraform fmt -check` and `terraform validate` on every push.
- The Terraform was also applied end to end against a local AWS simulator (moto). All 36 resources it supports were created; the budget and S3 lifecycle rules aren't simulated. A second `plan` showed **no changes**.

## Data sources

- [Open-Meteo](https://open-meteo.com/): free weather API, no key needed (CC BY 4.0)
- [National Weather Service API](https://www.weather.gov/documentation/services-web-api): U.S. government public data

## Next steps

- QuickSight dashboard on the curated tables
- Join with Metro Transit on-time data: does snowfall hurt bus reliability? (see [transit-stream-pipeline](https://github.com/seanlanning/transit-stream-pipeline))
- Remote Terraform state in S3 with locking

