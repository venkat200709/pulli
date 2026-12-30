resource "aws_s3_bucket" "deliveries" {
  bucket_prefix = "deliveries-"
}

resource "aws_s3_bucket_public_access_block" "deliveries" {
  bucket                  = aws_s3_bucket.deliveries.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_policy" "deliveries" {
  bucket = aws_s3_bucket.deliveries.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.deliveries.arn, "${aws_s3_bucket.deliveries.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })

  depends_on = [aws_s3_bucket_public_access_block.deliveries]
}

resource "aws_s3_bucket_server_side_encryption_configuration" "deliveries" {
  bucket = aws_s3_bucket.deliveries.id

  rule {
    bucket_key_enabled = true

    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

resource "aws_cloudwatch_log_group" "deliveries" {
  name_prefix       = "deliveries-"
  retention_in_days = 365
}

resource "aws_cloudwatch_log_stream" "deliveries" {
  name           = "S3Delivery"
  log_group_name = aws_cloudwatch_log_group.deliveries.name
}

resource "aws_iam_role" "deliveries" {
  name_prefix = "deliveries-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "firehose.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "deliveries" {
  role = aws_iam_role.deliveries.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:AbortMultipartUpload",
          "s3:GetBucketLocation",
          "s3:GetObject",
          "s3:ListBucket",
          "s3:ListBucketMultipartUploads",
          "s3:PutObject",
        ]
        Resource = [aws_s3_bucket.deliveries.arn, "${aws_s3_bucket.deliveries.arn}/*"]
      },
      {
        Effect   = "Allow"
        Action   = "logs:PutLogEvents"
        Resource = "${aws_cloudwatch_log_group.deliveries.arn}:*"
      },
    ]
  })
}

resource "aws_kinesis_firehose_delivery_stream" "deliveries" {
  name        = "deliveries"
  destination = "extended_s3"

  extended_s3_configuration {
    role_arn            = aws_iam_role.deliveries.arn
    bucket_arn          = aws_s3_bucket.deliveries.arn
    prefix              = "events/!{timestamp:yyyy/MM/dd}/"
    error_output_prefix = "errors/!{firehose:error-output-type}/!{timestamp:yyyy/MM/dd}/"
    buffering_size      = 64
    buffering_interval  = 300

    cloudwatch_logging_options {
      enabled         = true
      log_group_name  = aws_cloudwatch_log_group.deliveries.name
      log_stream_name = aws_cloudwatch_log_stream.deliveries.name
    }
  }
}
