resource "aws_vpc_peering_connection" "joined" {
  vpc_id      = aws_vpc.main.id
  peer_vpc_id = aws_vpc.second.id
  auto_accept = true
}
