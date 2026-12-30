resource "aws_eip" "way_out" {
  domain = "vpc"
}

resource "aws_nat_gateway" "way_out" {
  allocation_id = aws_eip.way_out.id
  subnet_id     = aws_subnet.main_public.id
}

resource "aws_route_table" "way_out" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.way_out.id
  }
}

resource "aws_route_table_association" "way_out_a" {
  subnet_id      = aws_subnet.main_private_a.id
  route_table_id = aws_route_table.way_out.id
}

resource "aws_route_table_association" "way_out_b" {
  subnet_id      = aws_subnet.main_private_b.id
  route_table_id = aws_route_table.way_out.id
}
