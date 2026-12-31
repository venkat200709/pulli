resource "aws_lightsail_container_service" "app" {
  name  = "app"
  power = "nano"
  scale = 1
}
