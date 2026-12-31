resource "aws_dynamodb_contributor_insights" "carts" {
  table_name = aws_dynamodb_table.carts.name
}
