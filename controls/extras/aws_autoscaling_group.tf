data "aws_ami" "workers" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-arm64"]
  }
}

resource "aws_security_group" "workers" {
  name_prefix = "workers-"
  description = "Traffic of these servers"
  vpc_id      = aws_vpc.main.id
}

resource "aws_launch_template" "workers" {
  name_prefix            = "workers-"
  image_id               = data.aws_ami.workers.id
  instance_type          = "t4g.micro"
  vpc_security_group_ids = [aws_security_group.workers.id]

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  block_device_mappings {
    device_name = "/dev/xvda"

    ebs {
      volume_size = 20
      encrypted   = true
    }
  }
}

resource "aws_autoscaling_group" "workers" {
  name_prefix         = "workers-"
  min_size            = 1
  max_size            = 3
  desired_capacity    = 2
  vpc_zone_identifier = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]

  launch_template {
    id      = aws_launch_template.workers.id
    version = "$Latest"
  }
}
