resource "aws_cloudwatch_log_group" "traffic" {
  name_prefix       = "traffic-"
  retention_in_days = 365
}

resource "aws_iam_role" "traffic" {
  name_prefix = "traffic-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "vpc-flow-logs.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "traffic" {
  role = aws_iam_role.traffic.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:DescribeLogStreams", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.traffic.arn}:*"
    }]
  })
}

resource "aws_flow_log" "traffic" {
  vpc_id          = aws_vpc.main.id
  traffic_type    = "ALL"
  log_destination = aws_cloudwatch_log_group.traffic.arn
  iam_role_arn    = aws_iam_role.traffic.arn
}
