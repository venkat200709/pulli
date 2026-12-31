resource "aws_iam_role" "pool" {
  name_prefix = "pool-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "rds.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_secretsmanager_secret" "pool" {
  name_prefix = "pool-"
}

resource "aws_iam_role_policy" "pool" {
  role = aws_iam_role.pool.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = aws_secretsmanager_secret.pool.arn
    }]
  })
}

resource "aws_security_group" "pool" {
  name_prefix = "pool-"
  description = "Traffic of this part"
  vpc_id      = aws_vpc.main.id
}

resource "aws_db_proxy" "pool" {
  name                   = "pool"
  engine_family          = "POSTGRESQL"
  role_arn               = aws_iam_role.pool.arn
  vpc_subnet_ids         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  vpc_security_group_ids = [aws_security_group.pool.id]
  require_tls            = true

  auth {
    auth_scheme = "SECRETS"
    iam_auth    = "REQUIRED"
    secret_arn  = aws_secretsmanager_secret.pool.arn
  }
}
