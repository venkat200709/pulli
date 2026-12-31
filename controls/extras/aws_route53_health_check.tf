resource "aws_route53_health_check" "site" {
  type              = "HTTPS"
  fqdn              = "www.example.com"
  port              = 443
  resource_path     = "/"
  failure_threshold = 3
  request_interval  = 30
}
