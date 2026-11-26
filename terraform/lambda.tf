# ---------------------------------------------------------------- packaging
data "archive_file" "ingest" {
  type        = "zip"
  source_dir  = "${path.module}/../src/ingest"
  output_path = "${path.module}/build/ingest.zip"
  excludes    = ["__pycache__"]
}

data "archive_file" "compact" {
  type        = "zip"
  source_dir  = "${path.module}/../src/compact"
  output_path = "${path.module}/build/compact.zip"
  excludes    = ["__pycache__"]
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

# ---------------------------------------------------------------- ingest
resource "aws_iam_role" "ingest" {
  name               = "${var.project}-ingest"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "ingest_logs" {
  role       = aws_iam_role.ingest.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Least privilege: ingest can only WRITE, and only under raw/.
data "aws_iam_policy_document" "ingest" {
  statement {
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.lake.arn}/raw/*"]
  }
}

resource "aws_iam_role_policy" "ingest" {
  role   = aws_iam_role.ingest.id
  policy = data.aws_iam_policy_document.ingest.json
}

resource "aws_cloudwatch_log_group" "ingest" {
  name              = "/aws/lambda/${var.project}-ingest"
  retention_in_days = 14
}

resource "aws_lambda_function" "ingest" {
  function_name    = "${var.project}-ingest"
  role             = aws_iam_role.ingest.arn
  runtime          = "python3.13"
  handler          = "handler.handler"
  filename         = data.archive_file.ingest.output_path
  source_code_hash = data.archive_file.ingest.output_base64sha256
  timeout          = 60
  memory_size      = 256

  environment {
    variables = {
      LAKE_BUCKET = aws_s3_bucket.lake.bucket
    }
  }

  depends_on = [aws_cloudwatch_log_group.ingest]
}

# ---------------------------------------------------------------- compact
resource "aws_iam_role" "compact" {
  name               = "${var.project}-compact"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "compact_logs" {
  role       = aws_iam_role.compact.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

data "aws_iam_policy_document" "compact" {
  statement {
    sid       = "RunAthena"
    actions   = ["athena:StartQueryExecution", "athena:GetQueryExecution", "athena:GetQueryResults"]
    resources = [aws_athena_workgroup.this.arn]
  }
  statement {
    sid = "ReadCatalog"
    actions = [
      "glue:GetDatabase", "glue:GetTable", "glue:GetPartition", "glue:GetPartitions",
      "glue:BatchCreatePartition", "glue:CreatePartition", "glue:DeletePartition", "glue:BatchDeletePartition",
    ]
    resources = [
      "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:catalog",
      "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:database/${local.db}",
      "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}:table/${local.db}/*",
    ]
  }
  statement {
    sid       = "ReadLake"
    actions   = ["s3:GetObject", "s3:ListBucket", "s3:GetBucketLocation"]
    resources = [aws_s3_bucket.lake.arn, "${aws_s3_bucket.lake.arn}/*"]
  }
  statement {
    sid       = "WriteCurated"
    actions   = ["s3:PutObject", "s3:DeleteObject", "s3:AbortMultipartUpload"]
    resources = ["${aws_s3_bucket.lake.arn}/curated/*"]
  }
  statement {
    sid = "AthenaResults"
    actions = [
      "s3:GetObject", "s3:PutObject", "s3:ListBucket", "s3:GetBucketLocation",
      "s3:AbortMultipartUpload", "s3:ListMultipartUploadParts",
    ]
    resources = [aws_s3_bucket.athena_results.arn, "${aws_s3_bucket.athena_results.arn}/*"]
  }
}

resource "aws_iam_role_policy" "compact" {
  role   = aws_iam_role.compact.id
  policy = data.aws_iam_policy_document.compact.json
}

resource "aws_cloudwatch_log_group" "compact" {
  name              = "/aws/lambda/${var.project}-compact"
  retention_in_days = 14
}

resource "aws_lambda_function" "compact" {
  function_name    = "${var.project}-compact"
  role             = aws_iam_role.compact.arn
  runtime          = "python3.13"
  handler          = "handler.handler"
  filename         = data.archive_file.compact.output_path
  source_code_hash = data.archive_file.compact.output_base64sha256
  timeout          = 300
  memory_size      = 256

  environment {
    variables = {
      LAKE_BUCKET      = aws_s3_bucket.lake.bucket
      GLUE_DATABASE    = local.db
      ATHENA_WORKGROUP = aws_athena_workgroup.this.name
    }
  }

  depends_on = [aws_cloudwatch_log_group.compact]
}
