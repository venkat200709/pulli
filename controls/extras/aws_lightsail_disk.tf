resource "aws_lightsail_disk" "blog" {
  name              = "blog"
  size_in_gb        = 32
  availability_zone = data.aws_availability_zones.available.names[0]
}

resource "aws_lightsail_disk_attachment" "blog" {
  disk_name     = aws_lightsail_disk.blog.name
  instance_name = aws_lightsail_instance.blog.name
  disk_path     = "/dev/xvdf"
}
