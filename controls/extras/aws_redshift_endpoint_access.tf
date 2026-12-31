resource "aws_redshift_endpoint_access" "analysts" {
  endpoint_name          = "analysts"
  cluster_identifier     = aws_redshift_cluster.warehouse.cluster_identifier
  subnet_group_name      = aws_redshift_subnet_group.analysts.id
  vpc_security_group_ids = [aws_security_group.analysts.id]
}

resource "aws_redshift_subnet_group" "analysts" {
  name       = "analysts"
  subnet_ids = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "analysts" {
  name_prefix = "analysts-"
  description = "Traffic of this data warehouse"
  vpc_id      = aws_vpc.main.id
}
