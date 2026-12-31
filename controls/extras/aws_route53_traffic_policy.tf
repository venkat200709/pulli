resource "aws_route53_traffic_policy" "steer" {
  name = "steer"
  document = jsonencode({
    AWSPolicyFormatVersion = "2015-10-01"
    RecordType             = "A"
    Endpoints              = { main = { Type = "value", Value = "192.0.2.10" } }
    StartEndpoint          = "main"
  })
}
