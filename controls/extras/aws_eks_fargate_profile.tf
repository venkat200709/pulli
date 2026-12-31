resource "aws_iam_role" "jobs" {
  name_prefix = "jobs-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "eks-fargate-pods.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "jobs" {
  role       = aws_iam_role.jobs.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSFargatePodExecutionRolePolicy"
}

resource "aws_eks_fargate_profile" "jobs" {
  cluster_name           = aws_eks_cluster.jobs.name
  fargate_profile_name   = "jobs"
  pod_execution_role_arn = aws_iam_role.jobs.arn
  subnet_ids             = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]

  selector {
    namespace = "jobs"
  }
}
