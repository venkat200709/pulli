resource "aws_efs_file_system" "shared" {
  encrypted = true
}

resource "aws_security_group" "shared" {
  name_prefix = "shared-"
  description = "Traffic of this folder"
  vpc_id      = aws_vpc.main.id
}

resource "aws_efs_mount_target" "shared_a" {
  file_system_id  = aws_efs_file_system.shared.id
  subnet_id       = aws_subnet.main_private_a.id
  security_groups = [aws_security_group.shared.id]
}

resource "aws_efs_mount_target" "shared_b" {
  file_system_id  = aws_efs_file_system.shared.id
  subnet_id       = aws_subnet.main_private_b.id
  security_groups = [aws_security_group.shared.id]
}
