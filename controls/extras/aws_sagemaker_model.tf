resource "aws_iam_role" "forecast" {
  name_prefix = "forecast-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "sagemaker.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_sagemaker_model" "forecast" {
  name                     = "forecast"
  execution_role_arn       = aws_iam_role.forecast.arn
  enable_network_isolation = true

  primary_container {
    image = "123456789012.dkr.ecr.us-east-1.amazonaws.com/forecast:latest"
  }
}
