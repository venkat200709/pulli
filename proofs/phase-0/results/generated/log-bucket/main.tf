resource "aws_s3_bucket" "app_logs" {
  bucket = "app-logs-${random_string.random_suffix.hex}"
  acl    = "private"

  versioning {
    enabled = true
  }

  logging {
    target_bucket = aws_s3_bucket.log_bucket.bucket
    target_prefix = "app-logs/"
  }
}

resource "aws_s3_bucket" "log_bucket" {
  bucket = "app-logs-logs-${random_string.random_suffix.hex}"
  acl    = "private"
}

resource "aws_s3_bucket_policy" "log_bucket_policy" {
  bucket = aws_s3_bucket.log_bucket.bucket

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action    = "s3:PutObject"
        Effect    = "Allow"
        Resource  = "${aws_s3_bucket.log_bucket.arn}/app-logs/*"
        Principal = "*"
      }
    ]
  })
}

resource "random_string" "random_suffix" {
  length  = 8
  special = false
}
