resource "aws_connect_instance" "support" {
  instance_alias           = "support"
  identity_management_type = "CONNECT_MANAGED"
  inbound_calls_enabled    = true
  outbound_calls_enabled   = true
}
