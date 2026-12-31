resource "aws_sagemaker_user_profile" "studio" {
  domain_id         = aws_sagemaker_domain.studio.id
  user_profile_name = "studio"
}

resource "aws_sagemaker_app" "studio" {
  domain_id         = aws_sagemaker_domain.studio.id
  user_profile_name = aws_sagemaker_user_profile.studio.user_profile_name
  app_name          = "default"
  app_type          = "JupyterServer"
}
