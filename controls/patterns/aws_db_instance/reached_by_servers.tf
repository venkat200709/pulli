resource "aws_vpc_security_group_ingress_rule" "orders_from_web" {
  security_group_id            = aws_security_group.orders.id
  description                  = "The web server"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = aws_security_group.web.id
}
