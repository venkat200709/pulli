resource "aws_security_group" "shop" {
  name_prefix = "shop-"
  description = "Traffic of this load balancer"
  vpc_id      = aws_vpc.main.id
}

resource "aws_lb" "shop" {
  name_prefix                = "shop-"
  internal                   = true
  load_balancer_type         = "application"
  security_groups            = [aws_security_group.shop.id]
  subnets                    = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  drop_invalid_header_fields = true
  enable_deletion_protection = true
}

resource "aws_lb_target_group" "shop" {
  name_prefix = "shop-"
  port        = 443
  protocol    = "HTTPS"
  vpc_id      = aws_vpc.main.id

  health_check {
    path     = "/"
    protocol = "HTTPS"
  }
}

resource "aws_lb_listener" "shop" {
  load_balancer_arn = aws_lb.shop.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = aws_acm_certificate.shop.arn

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.shop.arn
  }
}

resource "aws_acm_certificate" "shop" {
  domain_name       = "shop.example.com"
  validation_method = "DNS"
}
