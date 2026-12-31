resource "aws_elasticache_user_group_association" "guests" {
  user_group_id = aws_elasticache_user_group.sessions.user_group_id
  user_id       = aws_elasticache_user.guests.user_id
}

resource "aws_elasticache_user" "guests" {
  user_id       = "guests"
  user_name     = "guests"
  access_string = "on ~* +@read"
  engine        = "valkey"

  authentication_mode {
    type = "iam"
  }
}
