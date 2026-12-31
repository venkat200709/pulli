resource "aws_keyspaces_keyspace" "events" {
  name = "events"
}

resource "aws_keyspaces_table" "events" {
  keyspace_name = aws_keyspaces_keyspace.events.name
  table_name    = "events"

  schema_definition {
    column {
      name = "id"
      type = "text"
    }

    partition_key {
      name = "id"
    }
  }

  point_in_time_recovery {
    status = "ENABLED"
  }
}
