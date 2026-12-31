resource "aws_db_option_group" "audited" {
  name_prefix          = "audited-"
  engine_name          = "mysql"
  major_engine_version = "8.0"

  option {
    option_name = "MARIADB_AUDIT_PLUGIN"
  }
}
