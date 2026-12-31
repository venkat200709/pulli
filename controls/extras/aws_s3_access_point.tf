resource "aws_s3_access_point" "reports" {
  name   = "reports"
  bucket = aws_s3_bucket.files.id

  public_access_block_configuration {
    block_public_acls       = true
    block_public_policy     = true
    ignore_public_acls      = true
    restrict_public_buckets = true
  }
}
