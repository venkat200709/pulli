resource "aws_security_group" "events" {
  name_prefix = "events-"
  description = "Traffic of this event stream"
  vpc_id      = aws_vpc.main.id
}

resource "aws_msk_cluster" "events" {
  cluster_name           = "events"
  kafka_version          = "3.6.0"
  number_of_broker_nodes = 2

  broker_node_group_info {
    instance_type   = "kafka.t3.small"
    client_subnets  = [aws_subnet.main_private_a.id, aws_subnet.main_private_b.id]
    security_groups = [aws_security_group.events.id]

    storage_info {
      ebs_storage_info {
        volume_size = 100
      }
    }
  }

  encryption_info {
    encryption_in_transit {
      client_broker = "TLS"
      in_cluster    = true
    }
  }
}
