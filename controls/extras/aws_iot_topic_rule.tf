resource "aws_iam_role" "readings" {
  name_prefix = "readings-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "iot.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "readings" {
  name_prefix = "readings-"
  role        = aws_iam_role.readings.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "sqs:SendMessage"
      Resource = aws_sqs_queue.jobs.arn
    }]
  })
}

resource "aws_iot_topic_rule" "readings" {
  name        = "readings"
  enabled     = true
  sql         = "SELECT * FROM 'sensors/readings'"
  sql_version = "2016-03-23"

  sqs {
    queue_url  = aws_sqs_queue.jobs.url
    role_arn   = aws_iam_role.readings.arn
    use_base64 = false
  }
}
