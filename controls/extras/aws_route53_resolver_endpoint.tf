resource "aws_security_group" "names" {
  name_prefix = "names-"
  description = "Traffic of this part"
  vpc_id      = aws_vpc.main.id
}

resource "aws_route53_resolver_endpoint" "names" {
  name               = "names"
  direction          = "OUTBOUND"
  security_group_ids = [aws_security_group.names.id]

  ip_address {
    subnet_id = aws_subnet.main_private_a.id
  }

  ip_address {
    subnet_id = aws_subnet.main_private_b.id
  }
}
