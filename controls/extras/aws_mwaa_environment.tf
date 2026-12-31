resource "aws_security_group" "pipelines" {
  name_prefix = "pipelines-"
  description = "Traffic of this environment"
  vpc_id      = aws_vpc.main.id
}

resource "aws_vpc_security_group_ingress_rule" "pipelines" {
  security_group_id            = aws_security_group.pipelines.id
  description                  = "The parts of this environment"
  ip_protocol                  = "-1"
  referenced_security_group_id = aws_security_group.pipelines.id
}

resource "aws_iam_role" "pipelines" {
  name_prefix = "pipelines-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = ["airflow.amazonaws.com", "airflow-env.amazonaws.com"] }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "pipelines" {
  name_prefix = "pipelines-"
  role        = aws_iam_role.pipelines.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetAccountPublicAccessBlock", "logs:DescribeLogGroups", "cloudwatch:PutMetricData"]
        Resource = "*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetBucket*", "s3:GetObject*", "s3:List*"]
        Resource = [aws_s3_bucket.files.arn, "${aws_s3_bucket.files.arn}/*"]
      },
      {
        Effect   = "Allow"
        Action   = "airflow:PublishMetrics"
        Resource = "arn:aws:airflow:*:*:environment/*"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:GetLogEvents", "logs:GetLogRecord", "logs:GetLogGroupFields", "logs:GetQueryResults", "logs:PutLogEvents"]
        Resource = "arn:aws:logs:*:*:log-group:airflow-*"
      },
      {
        Effect   = "Allow"
        Action   = ["sqs:ChangeMessageVisibility", "sqs:DeleteMessage", "sqs:GetQueueAttributes", "sqs:GetQueueUrl", "sqs:ReceiveMessage", "sqs:SendMessage"]
        Resource = "arn:aws:sqs:*:*:airflow-celery-*"
      },
      {
        Effect    = "Allow"
        Action    = ["kms:Decrypt", "kms:DescribeKey", "kms:Encrypt", "kms:GenerateDataKey*"]
        Resource  = "*"
        Condition = { StringLike = { "kms:ViaService" = "sqs.*.amazonaws.com" } }
      },
    ]
  })
}

resource "aws_mwaa_environment" "pipelines" {
  name                  = "pipelines"
  dag_s3_path           = "dags/"
  execution_role_arn    = aws_iam_role.pipelines.arn
  source_bucket_arn     = aws_s3_bucket.files.arn
  webserver_access_mode = "PRIVATE_ONLY"

  network_configuration {
    security_group_ids = [aws_security_group.pipelines.id]
    subnet_ids         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  }

  depends_on = [aws_iam_role_policy.pipelines, aws_s3_bucket_versioning.pipelines]
}

resource "aws_vpc_security_group_egress_rule" "pipelines" {
  security_group_id            = aws_security_group.pipelines.id
  description                  = "The parts of this environment"
  ip_protocol                  = "-1"
  referenced_security_group_id = aws_security_group.pipelines.id
}

resource "aws_vpc_security_group_egress_rule" "pipelines_web" {
  security_group_id = aws_security_group.pipelines.id
  description       = "AWS and package servers"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_s3_bucket_versioning" "pipelines" {
  bucket = aws_s3_bucket.files.id

  versioning_configuration {
    status = "Enabled"
  }
}
