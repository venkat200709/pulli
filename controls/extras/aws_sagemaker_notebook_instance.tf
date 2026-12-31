resource "aws_iam_role" "research" {
  name_prefix = "research-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "sagemaker.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_security_group" "research" {
  name_prefix = "research-"
  description = "Traffic of this notebook"
  vpc_id      = aws_vpc.main.id
}

resource "aws_sagemaker_notebook_instance" "research" {
  name                   = "research"
  role_arn               = aws_iam_role.research.arn
  instance_type          = "ml.t3.medium"
  subnet_id              = aws_subnet.main_private_a.id
  security_groups        = [aws_security_group.research.id]
  direct_internet_access = "Disabled"
  root_access            = "Disabled"
}
