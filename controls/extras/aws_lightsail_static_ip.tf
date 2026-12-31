resource "aws_lightsail_static_ip" "blog" {
  name = "blog"
}

resource "aws_lightsail_static_ip_attachment" "blog" {
  static_ip_name = aws_lightsail_static_ip.blog.name
  instance_name  = aws_lightsail_instance.blog.name
}
