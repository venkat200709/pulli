resource "aws_secretsmanager_secret" "partner" {
  name_prefix             = "partner-"
  description             = "Key of our partner, filled in by hand"
  recovery_window_in_days = 30
}
