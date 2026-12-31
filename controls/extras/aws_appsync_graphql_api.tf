resource "aws_appsync_graphql_api" "shop" {
  name                = "shop"
  authentication_type = "AWS_IAM"

  schema = <<-EOT
    type Query {
      ping: String
    }
  EOT
}
