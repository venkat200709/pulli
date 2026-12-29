resource "aws_vpc_endpoint" "main_s3" {
  vpc_id          = aws_vpc.main.id
  service_name    = "com.amazonaws.us-east-1.s3"
  route_table_ids = [aws_vpc.main.main_route_table_id, aws_route_table.main_public.id]
}
