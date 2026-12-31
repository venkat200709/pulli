resource "aws_macie2_account" "main" {
  status                       = "ENABLED"
  finding_publishing_frequency = "SIX_HOURS"
}
