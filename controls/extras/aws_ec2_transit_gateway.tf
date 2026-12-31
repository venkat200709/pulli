resource "aws_ec2_transit_gateway" "hub" {
  description                    = "Connects the networks"
  auto_accept_shared_attachments = "disable"
}

resource "aws_ec2_transit_gateway_vpc_attachment" "hub" {
  transit_gateway_id = aws_ec2_transit_gateway.hub.id
  vpc_id             = aws_vpc.main.id
  subnet_ids         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}
