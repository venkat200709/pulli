resource "aws_db_subnet_group" "data" {
  name_prefix = "data-"
  subnet_ids  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
}
