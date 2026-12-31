resource "aws_lb_listener_rule" "api" {
  listener_arn = aws_lb_listener.shop.arn
  priority     = 100

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.shop.arn
  }

  condition {
    path_pattern {
      values = ["/api/*"]
    }
  }
}
