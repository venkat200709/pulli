resource "aws_lightsail_bucket" "files" {
  name      = "files"
  bundle_id = "small_1_0"
}
