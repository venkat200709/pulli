resource "aws_iam_role" "raw" {
  name_prefix = "raw-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "glue.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "raw" {
  role       = aws_iam_role.raw.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

resource "aws_glue_catalog_database" "raw" {
  name = "raw"
}

resource "aws_glue_crawler" "raw" {
  name          = "raw"
  role          = aws_iam_role.raw.arn
  database_name = aws_glue_catalog_database.raw.name
  schedule      = "cron(0 3 * * ? *)"

  s3_target {
    path = "s3://${aws_s3_bucket.raw.id}/raw/"
  }
}
