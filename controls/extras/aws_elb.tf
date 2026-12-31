resource "aws_security_group" "front" {
  name_prefix = "front-"
  description = "Traffic of this load balancer"
  vpc_id      = aws_vpc.main.id
}

resource "aws_elb" "front" {
  name            = "front"
  internal        = true
  subnets         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  security_groups = [aws_security_group.front.id]

  listener {
    lb_port           = 80
    lb_protocol       = "http"
    instance_port     = 80
    instance_protocol = "http"
  }

  health_check {
    target              = "HTTP:80/"
    healthy_threshold   = 2
    unhealthy_threshold = 2
    interval            = 30
    timeout             = 5
  }
}
