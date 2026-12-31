resource "aws_s3_bucket_accelerate_configuration" "fast" {
  bucket = aws_s3_bucket.files.id
  status = "Enabled"
}
