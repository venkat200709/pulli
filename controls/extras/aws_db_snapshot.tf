resource "aws_db_snapshot" "before_release" {
  db_instance_identifier = aws_db_instance.orders.identifier
  db_snapshot_identifier = "before-release"
}
