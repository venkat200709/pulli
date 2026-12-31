resource "aws_cognito_user_pool" "customers" {
  name = "customers"

  password_policy {
    minimum_length                   = 14
    require_lowercase                = true
    require_numbers                  = true
    require_symbols                  = true
    require_uppercase                = true
    temporary_password_validity_days = 7
  }
}

resource "aws_cognito_user_pool_client" "customers" {
  name         = "customers"
  user_pool_id = aws_cognito_user_pool.customers.id
}
