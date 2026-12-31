resource "aws_security_group" "scratch" {
  name_prefix = "scratch-"
  description = "Traffic of this file system"
  vpc_id      = aws_vpc.main.id
}

resource "aws_fsx_lustre_file_system" "scratch" {
  deployment_type             = "PERSISTENT_2"
  storage_capacity            = 1200
  per_unit_storage_throughput = 125
  subnet_ids                  = [aws_subnet.main_private_a.id]
  security_group_ids          = [aws_security_group.scratch.id]

  depends_on = [aws_vpc_security_group_egress_rule.scratch, aws_vpc_security_group_ingress_rule.scratch]
}

resource "aws_vpc_security_group_ingress_rule" "scratch" {
  security_group_id            = aws_security_group.scratch.id
  description                  = "The servers of this file system"
  ip_protocol                  = "tcp"
  from_port                    = 988
  to_port                      = 1023
  referenced_security_group_id = aws_security_group.scratch.id
}

resource "aws_vpc_security_group_egress_rule" "scratch" {
  security_group_id            = aws_security_group.scratch.id
  description                  = "The servers of this file system"
  ip_protocol                  = "tcp"
  from_port                    = 988
  to_port                      = 1023
  referenced_security_group_id = aws_security_group.scratch.id
}
