resource "aws_lightsail_instance" "blog" {
  name              = "blog"
  availability_zone = data.aws_availability_zones.available.names[0]
  blueprint_id      = "amazon_linux_2023"
  bundle_id         = "nano_3_0"
}

data "aws_availability_zones" "available" {
  state = "available"
}
