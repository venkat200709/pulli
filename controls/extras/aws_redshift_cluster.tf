resource "aws_redshift_subnet_group" "reports" {
  name       = "reports"
  subnet_ids = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "reports" {
  name_prefix = "reports-"
  description = "Traffic of this data warehouse"
  vpc_id      = aws_vpc.main.id
}

resource "aws_redshift_cluster" "reports" {
  cluster_identifier        = "reports"
  database_name             = "reports"
  node_type                 = "ra3.large"
  cluster_type              = "single-node"
  master_username           = "manager"
  manage_master_password    = true
  cluster_subnet_group_name = aws_redshift_subnet_group.reports.name
  vpc_security_group_ids    = [aws_security_group.reports.id]
  encrypted                 = true
  publicly_accessible       = false
  final_snapshot_identifier = "reports-final"
}
