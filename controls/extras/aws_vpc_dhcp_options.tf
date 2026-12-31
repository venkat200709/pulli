resource "aws_vpc_dhcp_options" "names" {
  domain_name_servers = ["AmazonProvidedDNS"]

  tags = {
    Name = "names"
  }
}

resource "aws_vpc_dhcp_options_association" "names" {
  vpc_id          = aws_vpc.main.id
  dhcp_options_id = aws_vpc_dhcp_options.names.id
}
