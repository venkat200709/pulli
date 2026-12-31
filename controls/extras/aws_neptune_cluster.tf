resource "aws_neptune_subnet_group" "people" {
  name_prefix = "people-"
  subnet_ids  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "people" {
  name_prefix = "people-"
  description = "Traffic of this graph database"
  vpc_id      = aws_vpc.main.id
}

resource "aws_neptune_cluster_parameter_group" "people" {
  name_prefix = "people-"
  family      = "neptune1.3"
}

resource "aws_neptune_cluster" "people" {
  cluster_identifier_prefix            = "people-"
  engine                               = "neptune"
  engine_version                       = "1.3.2.1"
  neptune_subnet_group_name            = aws_neptune_subnet_group.people.name
  neptune_cluster_parameter_group_name = aws_neptune_cluster_parameter_group.people.name
  vpc_security_group_ids               = [aws_security_group.people.id]
  storage_encrypted                    = true
  iam_database_authentication_enabled  = true
  backup_retention_period              = 7
  final_snapshot_identifier            = "people-final"
}

resource "aws_neptune_cluster_instance" "people" {
  identifier_prefix         = "people-"
  cluster_identifier        = aws_neptune_cluster.people.id
  engine                    = "neptune"
  instance_class            = "db.t4g.medium"
  neptune_subnet_group_name = aws_neptune_subnet_group.people.name
}
