resource "aws_dynamodb_table_item" "first" {
  table_name = aws_dynamodb_table.first.name
  hash_key   = aws_dynamodb_table.first.hash_key
  item = jsonencode({
    (aws_dynamodb_table.first.hash_key) = { S = "first" }
  })
}
