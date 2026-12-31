resource "aws_lambda_layer_version" "tools" {
  layer_name          = "tools"
  s3_bucket           = aws_s3_bucket.tools.id
  s3_key              = "layers/tools.zip"
  compatible_runtimes = ["python3.13"]
}
