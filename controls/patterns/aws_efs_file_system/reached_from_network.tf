resource "aws_vpc_security_group_ingress_rule" "shared_from_network" {
  security_group_id = aws_security_group.shared.id
  description       = "Everything inside the network"
  ip_protocol       = "tcp"
  from_port         = 2049
  to_port           = 2049
  cidr_ipv4         = aws_vpc.main.cidr_block
}
