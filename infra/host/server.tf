data "aws_ami" "pulli" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-x86_64"]
  }
}

resource "aws_security_group" "pulli" {
  name_prefix = "pulli-"
  description = "Traffic of the server that runs Pulli"
  vpc_id      = aws_vpc.pulli.id
}

resource "aws_vpc_security_group_ingress_rule" "https" {
  security_group_id = aws_security_group.pulli.id
  description       = "HTTPS from the internet"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_egress_rule" "out" {
  security_group_id = aws_security_group.pulli.id
  description       = "GitHub, the news sources, the model and the image registry"
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_iam_role" "pulli" {
  name_prefix = "pulli-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "session_manager" {
  role       = aws_iam_role.pulli.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "backups" {
  role = aws_iam_role.pulli.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject"]
      Resource = "${aws_s3_bucket.backups.arn}/*"
      }, {
      Effect   = "Allow"
      Action   = "s3:ListBucket"
      Resource = aws_s3_bucket.backups.arn
      }, {
      Effect   = "Allow"
      Action   = ["kms:Decrypt", "kms:GenerateDataKey"]
      Resource = aws_kms_key.backups.arn
    }]
  })
}

resource "aws_iam_instance_profile" "pulli" {
  name_prefix = "pulli-"
  role        = aws_iam_role.pulli.name
}

resource "aws_instance" "pulli" {
  ami                         = data.aws_ami.pulli.id
  instance_type               = "t3.xlarge"
  subnet_id                   = aws_subnet.public.id
  associate_public_ip_address = true
  vpc_security_group_ids      = [aws_security_group.pulli.id]
  iam_instance_profile        = aws_iam_instance_profile.pulli.name

  user_data = <<-START
    #!/bin/bash
    set -euo pipefail

    dnf install --assumeyes docker
    systemctl enable --now docker

    compose=/usr/libexec/docker/cli-plugins/docker-compose
    mkdir --parents "$(dirname "$compose")" /srv/pulli /srv/backups
    curl --fail --silent --show-error --location --output "$compose" \
      https://github.com/docker/compose/releases/download/v5.8.1/docker-compose-linux-x86_64
    echo "cf2713394ca63900da5d00e0be12045634cea93a504e1ab2f2ae24eed7f2d359  $compose" | sha256sum --check
    chmod 755 "$compose"
    chown 70 /srv/backups

    cat >/etc/systemd/system/pulli-backups.service <<'UNIT'
    [Service]
    Type=oneshot
    ExecStart=/usr/bin/aws s3 sync /srv/backups s3://${aws_s3_bucket.backups.bucket}/ --exclude *.part
    UNIT
    cat >/etc/systemd/system/pulli-backups.timer <<'UNIT'
    [Timer]
    OnCalendar=hourly
    Persistent=true
    [Install]
    WantedBy=timers.target
    UNIT
    systemctl enable --now pulli-backups.timer
  START

  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }

  root_block_device {
    encrypted   = true
    volume_type = "gp3"
    volume_size = 80
  }

  lifecycle {
    ignore_changes = [ami, user_data]
  }
}

output "address" {
  value = aws_instance.pulli.public_dns
}
