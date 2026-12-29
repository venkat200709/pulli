resource "aws_s3_bucket" "customer_invoices" {
  bucket = "customer-invoices-${var.environment}"
  acl    = "private"

  versioning {
    enabled = true
  }

  lifecycle_rule {
    id      = "keep-old-versions"
    enabled = true
    noncurrent_version_expiration {
      days = 365
    }
  }
}
