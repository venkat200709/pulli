resource "aws_cloudwatch_log_group" "app" {
  name              = "/pulli/app"
  retention_in_days = 90
}
