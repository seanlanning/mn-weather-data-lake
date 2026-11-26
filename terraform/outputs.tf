output "lake_bucket" {
  value = aws_s3_bucket.lake.bucket
}

output "athena_workgroup" {
  value = aws_athena_workgroup.this.name
}

output "glue_database" {
  value = local.db
}

output "ingest_function" {
  value = aws_lambda_function.ingest.function_name
}

output "compact_function" {
  value = aws_lambda_function.compact.function_name
}

output "try_it" {
  value = "Athena console -> workgroup '${aws_athena_workgroup.this.name}' -> SELECT * FROM ${local.db}.raw_weather ORDER BY ingested_at DESC LIMIT 20;"
}
