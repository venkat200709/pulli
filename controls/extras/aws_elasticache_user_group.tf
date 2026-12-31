resource "aws_elasticache_user" "sessions" {
  user_id       = "sessions"
  user_name     = "default"
  access_string = "on ~* +@read"
  engine        = "valkey"

  authentication_mode {
    type = "iam"
  }
}

resource "aws_elasticache_user_group" "sessions" {
  user_group_id = "sessions"
  engine        = "valkey"
  user_ids      = [aws_elasticache_user.sessions.user_id]
}
