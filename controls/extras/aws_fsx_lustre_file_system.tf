resource "aws_security_group" "scratch" {
  name_prefix = "scratch-"
  description = "Traffic of this file system"
  vpc_id      = aws_vpc.main.id
}

resource "aws_fsx_lustre_file_system" "scratch" {
  deployment_type             = "PERSISTENT_2"
  storage_capacity            = 1200
  per_unit_storage_throughput = 125
  subnet_ids                  = [aws_subnet.main_private_a.id]
  security_group_ids          = [aws_security_group.scratch.id]
}
