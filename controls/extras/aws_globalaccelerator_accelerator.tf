resource "aws_globalaccelerator_accelerator" "front" {
  name            = "front"
  ip_address_type = "IPV4"
  enabled         = true
}

resource "aws_globalaccelerator_listener" "front" {
  accelerator_arn = aws_globalaccelerator_accelerator.front.arn
  protocol        = "TCP"

  port_range {
    from_port = 443
    to_port   = 443
  }
}
