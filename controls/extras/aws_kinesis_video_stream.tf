resource "aws_kinesis_video_stream" "cameras" {
  name                    = "cameras"
  data_retention_in_hours = 24
}
