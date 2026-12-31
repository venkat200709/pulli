resource "aws_elasticache_parameter_group" "tuned" {
  name   = "tuned"
  family = "valkey8"

  parameter {
    name  = "maxmemory-policy"
    value = "allkeys-lru"
  }
}
