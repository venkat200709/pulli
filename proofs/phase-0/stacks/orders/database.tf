resource "aws_security_group" "database" {
  name_prefix = "orders-db-"
  description = "Orders database"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "Postgres from the web tier"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.web.id]
  }
}

resource "aws_db_subnet_group" "orders" {
  name_prefix = "orders-"
  subnet_ids  = aws_subnet.database[*].id
}

resource "aws_db_instance" "orders" {
  identifier_prefix           = "orders-"
  engine                      = "postgres"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  username                    = "orders"
  manage_master_user_password = true
  storage_encrypted           = true
  publicly_accessible         = false
  auto_minor_version_upgrade  = true
  multi_az                    = true
  deletion_protection         = true
  db_subnet_group_name        = aws_db_subnet_group.orders.name
  vpc_security_group_ids      = [aws_security_group.database.id]
}
