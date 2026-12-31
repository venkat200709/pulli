resource "aws_emrserverless_application" "reports" {
  name          = "reports"
  release_label = "emr-7.5.0"
  type          = "spark"
}
