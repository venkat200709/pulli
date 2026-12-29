resource "aws_s3_bucket" "logs" {
  bucket_prefix = "app-logs-"
}

resource "aws_kms_key" "logs" {
  description         = "Encrypts the logs bucket"
  enable_key_rotation = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id

  rule {
    bucket_key_enabled = true

    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.logs.arn
    }
  }
}
