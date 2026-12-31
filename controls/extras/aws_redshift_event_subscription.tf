resource "aws_sns_topic" "warehouse_news" {
  name_prefix       = "warehouse-news-"
  kms_master_key_id = "alias/aws/sns"
}

resource "aws_redshift_event_subscription" "warehouse_news" {
  name             = "warehouse-news"
  sns_topic_arn    = aws_sns_topic.warehouse_news.arn
  source_type      = "cluster"
  source_ids       = [aws_redshift_cluster.warehouse.id]
  severity         = "INFO"
  event_categories = ["configuration", "management", "monitoring", "security"]
}
