resource "aws_memorydb_subnet_group" "fast" {
  name_prefix = "fast-"
  subnet_ids  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "fast" {
  name_prefix = "fast-"
  description = "Traffic of this part"
  vpc_id      = aws_vpc.main.id
}

resource "aws_memorydb_user" "fast" {
  user_name     = "fast"
  access_string = "on ~* +@all"

  authentication_mode {
    type = "iam"
  }
}

resource "aws_memorydb_acl" "fast" {
  name_prefix = "fast-"
  user_names  = [aws_memorydb_user.fast.user_name]
}

resource "aws_memorydb_cluster" "fast" {
  name_prefix        = "fast-"
  acl_name           = aws_memorydb_acl.fast.name
  node_type          = "db.t4g.small"
  engine             = "valkey"
  num_shards         = 1
  tls_enabled        = true
  subnet_group_name  = aws_memorydb_subnet_group.fast.name
  security_group_ids = [aws_security_group.fast.id]
}
