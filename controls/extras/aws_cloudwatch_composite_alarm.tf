resource "aws_cloudwatch_composite_alarm" "trouble" {
  alarm_name        = "trouble"
  alarm_description = "Something needs a person"
  alarm_rule        = "ALARM(${aws_cloudwatch_metric_alarm.trouble.alarm_name})"
}
