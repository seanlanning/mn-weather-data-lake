variable "project" {
  description = "Name prefix for every resource."
  type        = string
  default     = "mn-weather"
}

variable "region" {
  description = "AWS region to deploy into."
  type        = string
  default     = "us-east-2"
}

variable "alert_email" {
  description = "Email for budget warnings and pipeline failure alerts (you must confirm the subscription email AWS sends)."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly AWS spend that triggers a warning email. This project should cost well under $1/month."
  type        = number
  default     = 5
}

variable "ingest_schedule" {
  description = "How often to pull weather + alerts."
  type        = string
  default     = "rate(1 hour)"
}

variable "compact_schedule" {
  description = "When to compact yesterday's raw JSON into Parquet (UTC)."
  type        = string
  default     = "cron(30 6 * * ? *)"
}

variable "raw_retention_days" {
  description = "Delete raw JSON after this many days (curated Parquet is kept)."
  type        = number
  default     = 90
}
