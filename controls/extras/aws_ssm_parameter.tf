resource "aws_ssm_parameter" "level" {
  name  = "/app/level"
  type  = "String"
  value = "info"
}
