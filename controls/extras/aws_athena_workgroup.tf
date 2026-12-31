resource "aws_athena_workgroup" "reports" {
  name = "reports"

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true

    result_configuration {
      output_location = "s3://${aws_s3_bucket.files.bucket}/reports/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}
