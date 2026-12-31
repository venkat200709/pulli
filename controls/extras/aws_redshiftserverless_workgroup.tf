resource "aws_redshiftserverless_namespace" "numbers" {
  namespace_name        = "numbers"
  db_name               = "numbers"
  manage_admin_password = true
}

resource "aws_security_group" "numbers" {
  name_prefix = "numbers-"
  description = "Traffic of this part"
  vpc_id      = aws_vpc.main.id
}

resource "aws_redshiftserverless_workgroup" "numbers" {
  workgroup_name       = "numbers"
  namespace_name       = aws_redshiftserverless_namespace.numbers.namespace_name
  base_capacity        = 32
  publicly_accessible  = false
  enhanced_vpc_routing = true
  subnet_ids           = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  security_group_ids   = [aws_security_group.numbers.id]
}
