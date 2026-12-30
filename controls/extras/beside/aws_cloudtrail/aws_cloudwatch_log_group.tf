resource "aws_cloudwatch_log_group" "calls" {
  name_prefix       = "calls-"
  retention_in_days = 365
}

resource "aws_iam_role" "calls" {
  name_prefix = "calls-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "cloudtrail.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "calls" {
  name_prefix = "calls-"
  role        = aws_iam_role.calls.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.calls.arn}:*"
    }]
  })
}

resource "aws_cloudtrail" "audit" {
  cloud_watch_logs_group_arn = "${aws_cloudwatch_log_group.calls.arn}:*"
  cloud_watch_logs_role_arn  = aws_iam_role.calls.arn
}
