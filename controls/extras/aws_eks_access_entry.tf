resource "aws_iam_role" "developers" {
  name_prefix = "developers-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_eks_access_entry" "developers" {
  cluster_name      = aws_eks_cluster.platform.name
  principal_arn     = aws_iam_role.developers.arn
  kubernetes_groups = ["developers"]
  type              = "STANDARD"
}
