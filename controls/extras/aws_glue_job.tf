resource "aws_iam_role" "cleaning" {
  name_prefix = "cleaning-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "glue.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "cleaning" {
  role       = aws_iam_role.cleaning.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSGlueServiceRole"
}

resource "aws_glue_job" "cleaning" {
  name         = "cleaning"
  role_arn     = aws_iam_role.cleaning.arn
  glue_version = "4.0"

  command {
    script_location = "s3://${aws_s3_bucket.files.bucket}/cleaning.py"
    python_version  = "3"
  }
}
