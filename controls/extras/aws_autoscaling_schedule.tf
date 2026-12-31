resource "aws_autoscaling_schedule" "night" {
  scheduled_action_name  = "night"
  autoscaling_group_name = aws_autoscaling_group.night.name
  recurrence             = "0 20 * * *"
  min_size               = 0
  max_size               = 1
  desired_capacity       = 0
}
