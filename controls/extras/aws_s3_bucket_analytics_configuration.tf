resource "aws_s3_bucket_analytics_configuration" "habits" {
  bucket = aws_s3_bucket.files.id
  name   = "habits"

  storage_class_analysis {
    data_export {
      destination {
        s3_bucket_destination {
          bucket_arn = aws_s3_bucket.second.arn
        }
      }
    }
  }
}
