resource "aws_kms_key" "orders" {
  description         = "Encrypts this database"
  enable_key_rotation = true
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
  kms_key_id                  = aws_kms_key.orders.arn
  multi_az                    = true
  auto_minor_version_upgrade  = true
  deletion_protection         = true
  backup_retention_period     = 7
  final_snapshot_identifier   = "orders-final"
}
