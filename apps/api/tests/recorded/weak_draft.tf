resource "aws_s3_bucket" "build_files" {
  bucket_prefix = "build-files-"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "build_files" {
  bucket = aws_s3_bucket.build_files.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "build_files" {
  bucket                  = aws_s3_bucket.build_files.id
  block_public_acls       = true
  block_public_policy     = false
  ignore_public_acls      = true
  restrict_public_buckets = false
}

resource "aws_s3_bucket_lifecycle_configuration" "build_files" {
  bucket = aws_s3_bucket.build_files.id

  rule {
    id     = "expire"
    status = "Enabled"

    filter {}

    expiration {
      days = 30
    }
  }
}
