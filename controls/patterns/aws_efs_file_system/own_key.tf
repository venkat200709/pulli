resource "aws_kms_key" "shared" {
  description         = "Encrypts this folder"
  enable_key_rotation = true
}

resource "aws_efs_file_system" "shared" {
  encrypted  = true
  kms_key_id = aws_kms_key.shared.arn
}
