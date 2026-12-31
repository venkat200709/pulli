resource "aws_eks_addon" "network" {
  cluster_name = aws_eks_cluster.platform.name
  addon_name   = "vpc-cni"
}
