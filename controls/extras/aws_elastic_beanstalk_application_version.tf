resource "aws_elastic_beanstalk_application" "shop" {
  name = "shop"
}

resource "aws_s3_object" "shop" {
  bucket = aws_s3_bucket.files.id
  key    = "shop.zip"
  source = "shop.zip"
}

resource "aws_elastic_beanstalk_application_version" "shop" {
  name        = "shop"
  application = aws_elastic_beanstalk_application.shop.name
  bucket      = aws_s3_bucket.files.id
  key         = aws_s3_object.shop.id
}
