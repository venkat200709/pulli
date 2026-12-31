resource "aws_dynamodb_kinesis_streaming_destination" "changes" {
  table_name = aws_dynamodb_table.changes.name
  stream_arn = aws_kinesis_stream.changes.arn
}
