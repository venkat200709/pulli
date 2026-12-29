resource "aws_vpc_security_group_ingress_rule" "shared_from_web" {
  security_group_id            = aws_security_group.shared.id
  description                  = "The web server"
  ip_protocol                  = "tcp"
  from_port                    = 2049
  to_port                      = 2049
  referenced_security_group_id = aws_security_group.web.id
}
