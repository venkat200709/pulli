resource "aws_kms_alias" "signing" {
  name          = "alias/example"
  target_key_id = aws_kms_key.signing.id
}
