resource "aws_athena_database" "logs" {
  name   = "logs"
  bucket = aws_s3_bucket.files.id

  encryption_configuration {
    encryption_option = "SSE_S3"
  }
}
