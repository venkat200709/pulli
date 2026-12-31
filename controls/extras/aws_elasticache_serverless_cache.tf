resource "aws_security_group" "sessions" {
  name_prefix = "sessions-"
  description = "Traffic of this cache"
  vpc_id      = aws_vpc.main.id
}

resource "aws_elasticache_serverless_cache" "sessions" {
  name               = "sessions"
  engine             = "valkey"
  subnet_ids         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
  security_group_ids = [aws_security_group.sessions.id]
}
