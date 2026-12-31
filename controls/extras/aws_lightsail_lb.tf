resource "aws_lightsail_lb" "front" {
  name              = "front"
  health_check_path = "/"
  instance_port     = 80
}
