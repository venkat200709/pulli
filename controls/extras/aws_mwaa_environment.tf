resource "aws_security_group" "airflow" {
  name_prefix = "airflow-"
  description = "Traffic of this environment"
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "airflow" {
  security_group_id            = aws_security_group.airflow.id
  description                  = "The parts of this environment"
  ip_protocol                  = "-1"
  referenced_security_group_id = aws_security_group.airflow.id
}

resource "aws_iam_role" "airflow" {
  name_prefix = "airflow-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = ["airflow.amazonaws.com", "airflow-env.amazonaws.com"] }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "airflow" {
  name_prefix = "airflow-"
  role        = aws_iam_role.airflow.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetBucketPublicAccessBlock", "s3:GetObject", "s3:ListBucket"]
      Resource = [aws_s3_bucket.files.arn, "${aws_s3_bucket.files.arn}/*"]
    }]
  })
}

resource "aws_mwaa_environment" "airflow" {
  name                  = "airflow"
  dag_s3_path           = "dags/"
  execution_role_arn    = aws_iam_role.airflow.arn
  source_bucket_arn     = aws_s3_bucket.files.arn
  webserver_access_mode = "PRIVATE_ONLY"

  network_configuration {
    security_group_ids = [aws_security_group.airflow.id]
    subnet_ids         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  }
}
