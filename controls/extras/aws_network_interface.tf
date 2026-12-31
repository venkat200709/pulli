resource "aws_network_interface" "second_card" {
  subnet_id = aws_subnet.main_private_a.id
}
