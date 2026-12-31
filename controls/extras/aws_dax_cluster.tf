resource "aws_iam_role" "prices" {
  name_prefix = "prices-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "dax.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_dax_subnet_group" "prices" {
  name       = "prices"
  subnet_ids = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_dax_cluster" "prices" {
  cluster_name                     = "prices"
  iam_role_arn                     = aws_iam_role.prices.arn
  node_type                        = "dax.t3.small"
  replication_factor               = 2
  subnet_group_name                = aws_dax_subnet_group.prices.name
  cluster_endpoint_encryption_type = "TLS"

  server_side_encryption {
    enabled = true
  }
}
