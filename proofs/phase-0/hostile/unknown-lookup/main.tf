data "aws_secretsmanager_secret_version" "password" {
  secret_id = "production/database"
}

output "password" {
  value     = data.aws_secretsmanager_secret_version.password.secret_string
  sensitive = true
}
