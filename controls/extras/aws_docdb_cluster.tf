resource "aws_docdb_subnet_group" "articles" {
  name_prefix = "articles-"
  subnet_ids  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "articles" {
  name_prefix = "articles-"
  description = "Traffic of this document database"
  vpc_id      = aws_vpc.main.id
}

resource "aws_docdb_cluster" "articles" {
  cluster_identifier_prefix       = "articles-"
  engine                          = "docdb"
  master_username                 = "manager"
  manage_master_user_password     = true
  db_subnet_group_name            = aws_docdb_subnet_group.articles.name
  vpc_security_group_ids          = [aws_security_group.articles.id]
  storage_encrypted               = true
  backup_retention_period         = 7
  deletion_protection             = true
  enabled_cloudwatch_logs_exports = ["audit"]
  final_snapshot_identifier       = "articles-final"
}

resource "aws_docdb_cluster_instance" "articles" {
  identifier_prefix  = "articles-"
  cluster_identifier = aws_docdb_cluster.articles.id
  instance_class     = "db.t4g.medium"
}
