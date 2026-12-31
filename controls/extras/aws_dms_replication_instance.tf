resource "aws_security_group" "moving" {
  name_prefix = "moving-"
  description = "Traffic of this migration"
  vpc_id      = aws_vpc.main.id
}

resource "aws_dms_replication_subnet_group" "moving" {
  replication_subnet_group_id          = "moving"
  replication_subnet_group_description = "Where the migration runs"
  subnet_ids                           = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_dms_replication_instance" "moving" {
  replication_instance_id     = "moving"
  replication_instance_class  = "dms.t3.medium"
  allocated_storage           = 50
  publicly_accessible         = false
  auto_minor_version_upgrade  = true
  replication_subnet_group_id = aws_dms_replication_subnet_group.moving.id
  vpc_security_group_ids      = [aws_security_group.moving.id]
}
