resource "aws_vpc_security_group_ingress_rule" "orders_from_network" {
  security_group_id = aws_security_group.orders.id
  description       = "Everything inside the network"
  ip_protocol       = "tcp"
  from_port         = 5432
  to_port           = 5432
  cidr_ipv4         = aws_vpc.main.cidr_block
}
