resource "aws_sagemaker_endpoint_configuration" "forecast" {
  name = "forecast"

  production_variants {
    variant_name           = "main"
    model_name             = aws_sagemaker_model.forecast.name
    initial_instance_count = 1
    instance_type          = "ml.t2.medium"
  }
}

resource "aws_sagemaker_endpoint" "forecast" {
  name                 = "forecast"
  endpoint_config_name = aws_sagemaker_endpoint_configuration.forecast.name
}
