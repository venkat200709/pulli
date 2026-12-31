resource "aws_s3_bucket_inventory" "listing" {
  bucket                   = aws_s3_bucket.files.id
  name                     = "listing"
  included_object_versions = "Current"

  schedule {
    frequency = "Weekly"
  }

  destination {
    bucket {
      bucket_arn = aws_s3_bucket.second.arn
      format     = "CSV"
      prefix     = "listing"
    }
  }
}
