resource "aws_msk_configuration" "events" {
  name              = "events"
  kafka_versions    = ["3.6.0"]
  server_properties = "auto.create.topics.enable = false\nlog.retention.hours = 168\n"
}
