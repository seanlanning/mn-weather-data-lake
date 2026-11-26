# Glue Data Catalog: table definitions Athena uses to query files in S3.
# Raw tables use partition projection, so new days are queryable instantly
# with no crawler (crawlers cost money and add delay).

resource "aws_glue_catalog_database" "this" {
  name = replace(var.project, "-", "_")
}

locals {
  db       = aws_glue_catalog_database.this.name
  lake_uri = "s3://${aws_s3_bucket.lake.bucket}"

  raw_tables = {
    weather = [
      ["city", "string"], ["latitude", "double"], ["longitude", "double"],
      ["observed_at", "string"], ["temperature_f", "double"], ["feels_like_f", "double"],
      ["wind_mph", "double"], ["wind_gust_mph", "double"], ["precipitation_in", "double"],
      ["snowfall_in", "double"], ["weather_code", "int"], ["ingested_at", "string"],
    ]
    alerts = [
      ["alert_id", "string"], ["event", "string"], ["severity", "string"], ["urgency", "string"],
      ["certainty", "string"], ["headline", "string"], ["area_desc", "string"], ["sent", "string"],
      ["effective", "string"], ["expires", "string"], ["ingested_at", "string"],
    ]
  }

  curated_tables = {
    weather = [
      ["city", "string"], ["latitude", "double"], ["longitude", "double"],
      ["observed_at", "timestamp"], ["temperature_f", "double"], ["feels_like_f", "double"],
      ["wind_mph", "double"], ["wind_gust_mph", "double"], ["precipitation_in", "double"],
      ["snowfall_in", "double"], ["weather_code", "int"], ["ingested_at", "timestamp"],
    ]
    alerts = [
      ["alert_id", "string"], ["event", "string"], ["severity", "string"], ["urgency", "string"],
      ["certainty", "string"], ["headline", "string"], ["area_desc", "string"],
      ["sent", "timestamp"], ["effective", "timestamp"], ["expires", "timestamp"],
      ["last_seen_at", "timestamp"],
    ]
  }
}

# ---------------------------------------------------------------- raw (JSON, projected)
resource "aws_glue_catalog_table" "raw" {
  for_each      = local.raw_tables
  database_name = local.db
  name          = "raw_${each.key}"
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    "classification"              = "json"
    "projection.enabled"          = "true"
    "projection.dt.type"          = "date"
    "projection.dt.format"        = "yyyy-MM-dd"
    "projection.dt.range"         = "2026-01-01,NOW"
    "projection.dt.interval"      = "1"
    "projection.dt.interval.unit" = "DAYS"
    "storage.location.template"   = "${local.lake_uri}/raw/${each.key}/dt=$${dt}/"
  }

  partition_keys {
    name = "dt"
    type = "string"
  }

  storage_descriptor {
    location      = "${local.lake_uri}/raw/${each.key}/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.openx.data.jsonserde.JsonSerDe"
      parameters = {
        "ignore.malformed.json" = "true" # one bad line never breaks a query
      }
    }

    dynamic "columns" {
      for_each = each.value
      content {
        name = columns.value[0]
        type = columns.value[1]
      }
    }
  }
}

# ---------------------------------------------------------------- curated (Parquet)
resource "aws_glue_catalog_table" "curated" {
  for_each      = local.curated_tables
  database_name = local.db
  name          = "curated_${each.key}"
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    "classification"      = "parquet"
    "parquet.compression" = "SNAPPY"
  }

  partition_keys {
    name = "dt"
    type = "string"
  }

  storage_descriptor {
    location      = "${local.lake_uri}/curated/${each.key}/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    dynamic "columns" {
      for_each = each.value
      content {
        name = columns.value[0]
        type = columns.value[1]
      }
    }
  }
}

# ---------------------------------------------------------------- athena
resource "aws_athena_workgroup" "this" {
  name          = local.db
  force_destroy = true

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 1073741824 # 1 GB hard cap per query = cost guard

    result_configuration {
      output_location = "s3://${aws_s3_bucket.athena_results.bucket}/results/"
    }
  }
}

# Saved queries show up in the Athena console under "Saved queries".
resource "aws_athena_named_query" "analysis" {
  for_each  = fileset("${path.module}/../sql", "*.sql")
  name      = trimsuffix(each.value, ".sql")
  workgroup = aws_athena_workgroup.this.name
  database  = local.db
  query     = file("${path.module}/../sql/${each.value}")
}
