resource "aws_accessanalyzer_analyzer" "outside" {
  analyzer_name = "outside"
  type          = "ACCOUNT"
}
