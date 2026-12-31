data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

resource "aws_iot_policy" "sensors" {
  name = "sensors"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "iot:Publish"
      Resource = "arn:aws:iot:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:topic/sensors/*"
    }]
  })
}
