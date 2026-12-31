data "aws_caller_identity" "current" {}

resource "aws_lightsail_bucket" "files" {
  name      = "files-${data.aws_caller_identity.current.account_id}"
  bundle_id = "small_1_0"
}
