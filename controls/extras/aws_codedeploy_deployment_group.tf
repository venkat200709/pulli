resource "aws_iam_role" "rollout" {
  name_prefix = "rollout-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "codedeploy.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "rollout" {
  role       = aws_iam_role.rollout.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSCodeDeployRole"
}

resource "aws_codedeploy_app" "rollout" {
  name             = "rollout"
  compute_platform = "Server"
}

resource "aws_codedeploy_deployment_group" "rollout" {
  app_name               = aws_codedeploy_app.rollout.name
  deployment_group_name  = "rollout"
  service_role_arn       = aws_iam_role.rollout.arn
  deployment_config_name = "CodeDeployDefault.OneAtATime"

  ec2_tag_set {
    ec2_tag_filter {
      key   = "Name"
      type  = "KEY_AND_VALUE"
      value = "rollout"
    }
  }

  auto_rollback_configuration {
    enabled = true
    events  = ["DEPLOYMENT_FAILURE"]
  }
}
