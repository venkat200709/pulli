resource "aws_kms_key" "signing" {
  description             = "Key for signing"
  enable_key_rotation     = true
  deletion_window_in_days = 30
}

resource "aws_kms_alias" "signing" {
  name_prefix   = "alias/signing-"
  target_key_id = aws_kms_key.signing.id
}
