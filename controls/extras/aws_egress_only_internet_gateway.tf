resource "aws_egress_only_internet_gateway" "way_out" {
  vpc_id = aws_vpc.main.id
}
