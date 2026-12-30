resource "aws_db_subnet_group" "shop" {
  name_prefix = "shop-"
  subnet_ids  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "shop" {
  name_prefix = "shop-"
  description = "Traffic of this database"
  vpc_id      = aws_vpc.main.id
}

resource "aws_rds_cluster" "shop" {
  cluster_identifier_prefix   = "shop-"
  engine                      = "aurora-postgresql"
  database_name               = "shop"
  master_username             = "manager"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.shop.name
  vpc_security_group_ids      = [aws_security_group.shop.id]
  storage_encrypted           = true
  deletion_protection         = true
  backup_retention_period     = 7
  final_snapshot_identifier   = "shop-final"
}

resource "aws_rds_cluster_instance" "shop" {
  identifier_prefix    = "shop-"
  cluster_identifier   = aws_rds_cluster.shop.id
  engine               = aws_rds_cluster.shop.engine
  instance_class       = "db.t4g.medium"
  db_subnet_group_name = aws_db_subnet_group.shop.name
}
