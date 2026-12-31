resource "aws_iam_role" "helper" {
  name_prefix = "helper-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lexv2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_lexv2models_bot" "helper" {
  name                        = "helper"
  role_arn                    = aws_iam_role.helper.arn
  idle_session_ttl_in_seconds = 300

  data_privacy {
    child_directed = false
  }
}
