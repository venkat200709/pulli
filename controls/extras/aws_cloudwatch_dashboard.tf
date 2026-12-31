resource "aws_cloudwatch_dashboard" "overview" {
  dashboard_name = "overview"
  dashboard_body = jsonencode({
    widgets = [{
      type   = "metric"
      x      = 0
      y      = 0
      width  = 12
      height = 6
      properties = {
        title   = "CPU"
        region  = "us-east-1"
        stat    = "Average"
        period  = 300
        metrics = [["AWS/EC2", "CPUUtilization"]]
      }
    }]
  })
}
