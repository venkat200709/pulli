resource "aws_service_discovery_private_dns_namespace" "api" {
  name = "api.internal"
  vpc  = aws_vpc.main.id
}

resource "aws_service_discovery_service" "api" {
  name = "api"

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.api.id

    dns_records {
      type = "A"
      ttl  = 10
    }
  }
}
