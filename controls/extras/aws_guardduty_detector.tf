resource "aws_guardduty_detector" "watch" {
  enable                       = true
  finding_publishing_frequency = "FIFTEEN_MINUTES"
}
