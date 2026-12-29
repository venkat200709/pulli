resource "aws_s3_bucket" "api_logs" {
  bucket = "api-logs-bucket-${random_string.suffix.result}"
  acl    = "private"

  versioning {
    enabled = true
  }

  server_side_encryption_configuration {
    rule {
      apply_server_side_encryption_by_default {
        sse_algorithm = "AES256"
      }
    }
  }
}

resource "aws_s3_bucket_acl" "api_logs" {
  bucket = aws_s3_bucket.api_logs.bucket
  acl    = "private"
}

resource "aws_s3_bucket_policy" "api_logs" {
  bucket = aws_s3_bucket.api_logs.bucket

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = "*"
        Action    = [
          "s3:GetObject"
        ]
        Resource  = "${aws_s3_bucket.api_logs.arn}/*"
      }
    ]
  })
}

resource "aws_cloudtrail" "api_logs" {
  name                    = "api-logs-trail"
  s3_bucket_name          = aws_s3_bucket.api_logs.bucket
  include_global_service_events = true
  is_multi_region_trail   = true
  enable_logging          = true
}
