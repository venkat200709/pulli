resource "aws_db_parameter_group" "tuned" {
  name_prefix = "tuned-"
  family      = "postgres17"

  parameter {
    name  = "log_connections"
    value = "1"
  }
}
