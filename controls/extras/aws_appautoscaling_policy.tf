resource "aws_appautoscaling_target" "busy" {
  service_namespace  = "dynamodb"
  resource_id        = "table/${aws_dynamodb_table.busy.name}"
  scalable_dimension = "dynamodb:table:ReadCapacityUnits"
  min_capacity       = 5
  max_capacity       = 100
}

resource "aws_appautoscaling_policy" "busy" {
  name               = "busy"
  policy_type        = "TargetTrackingScaling"
  service_namespace  = aws_appautoscaling_target.busy.service_namespace
  resource_id        = aws_appautoscaling_target.busy.resource_id
  scalable_dimension = aws_appautoscaling_target.busy.scalable_dimension

  target_tracking_scaling_policy_configuration {
    target_value = 70

    predefined_metric_specification {
      predefined_metric_type = "DynamoDBReadCapacityUtilization"
    }
  }
}
