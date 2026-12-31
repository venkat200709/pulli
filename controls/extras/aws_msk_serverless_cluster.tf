resource "aws_security_group" "events" {
  name_prefix = "events-"
  description = "Traffic of this event stream"
  vpc_id      = aws_vpc.main.id
}

resource "aws_msk_serverless_cluster" "events" {
  cluster_name = "events"

  vpc_config {
    subnet_ids         = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
    security_group_ids = [aws_security_group.events.id]
  }

  client_authentication {
    sasl {
      iam {
        enabled = true
      }
    }
  }
}
