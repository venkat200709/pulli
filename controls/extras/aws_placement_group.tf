resource "aws_placement_group" "close" {
  name     = "close"
  strategy = "cluster"
}
