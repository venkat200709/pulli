resource "aws_iam_role" "search" {
  name_prefix = "search-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "kendra.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "search" {
  name_prefix = "search-"
  role        = aws_iam_role.search.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:DescribeLogGroups", "logs:DescribeLogStreams", "logs:PutLogEvents"]
      Resource = "*"
    }]
  })
}

resource "aws_kendra_index" "search" {
  name     = "search"
  edition  = "DEVELOPER_EDITION"
  role_arn = aws_iam_role.search.arn
}
