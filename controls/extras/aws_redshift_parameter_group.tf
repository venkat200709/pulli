resource "aws_redshift_parameter_group" "strict" {
  name   = "strict"
  family = "redshift-1.0"

  parameter {
    name  = "require_ssl"
    value = "true"
  }
}
