resource "aws_sns_topic" "database_news" {
  name_prefix       = "database-news-"
  kms_master_key_id = "alias/aws/sns"
}

resource "aws_db_event_subscription" "database_news" {
  name_prefix      = "database-news-"
  sns_topic        = aws_sns_topic.database_news.arn
  source_type      = "db-instance"
  source_ids       = [aws_db_instance.orders.identifier]
  event_categories = ["availability", "failure", "low storage", "maintenance"]
}
