resource "aws_db_subnet_group" "orders" {
  name_prefix = "orders-"
  subnet_ids  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "orders" {
  name_prefix = "orders-"
  description = "Traffic of this database"
  vpc_id      = aws_vpc.main.id
}

resource "aws_db_instance" "orders" {
  identifier_prefix           = "orders-"
  engine                      = "postgres"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  username                    = "manager"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.orders.name
  vpc_security_group_ids      = [aws_security_group.orders.id]
  publicly_accessible         = false
  storage_encrypted           = true
  multi_az                    = true
  auto_minor_version_upgrade  = true
  deletion_protection         = true
  backup_retention_period     = 7
  final_snapshot_identifier   = "orders-final"
}
