resource "aws_elasticache_subnet_group" "pages" {
  name       = "pages"
  subnet_ids = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}

resource "aws_security_group" "pages" {
  name_prefix = "pages-"
  description = "Traffic of this cache"
  vpc_id      = aws_vpc.main.id
}

resource "aws_elasticache_cluster" "pages" {
  cluster_id         = "pages"
  engine             = "memcached"
  node_type          = "cache.t4g.micro"
  num_cache_nodes    = 2
  port               = 11211
  subnet_group_name  = aws_elasticache_subnet_group.pages.name
  security_group_ids = [aws_security_group.pages.id]
}
