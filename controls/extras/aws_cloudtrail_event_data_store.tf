resource "aws_cloudtrail_event_data_store" "events" {
  name                           = "events"
  retention_period               = 365
  multi_region_enabled           = true
  termination_protection_enabled = true
}
