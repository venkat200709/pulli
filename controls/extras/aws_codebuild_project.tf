resource "aws_iam_role" "builds" {
  name_prefix = "builds-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "codebuild.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "builds" {
  name_prefix = "builds-"
  role        = aws_iam_role.builds.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
      Resource = "${aws_cloudwatch_log_group.builds.arn}:*"
    }]
  })
}

resource "aws_cloudwatch_log_group" "builds" {
  name              = "/aws/codebuild/builds"
  retention_in_days = 90
}

resource "aws_codebuild_project" "builds" {
  name         = "builds"
  service_role = aws_iam_role.builds.arn

  artifacts {
    type = "NO_ARTIFACTS"
  }

  environment {
    compute_type = "BUILD_GENERAL1_SMALL"
    image        = "aws/codebuild/amazonlinux2-x86_64-standard:5.0"
    type         = "LINUX_CONTAINER"
  }

  logs_config {
    cloudwatch_logs {
      group_name = aws_cloudwatch_log_group.builds.name
    }
  }

  source {
    type     = "GITHUB"
    location = "https://github.com/example/shop.git"
  }
}
