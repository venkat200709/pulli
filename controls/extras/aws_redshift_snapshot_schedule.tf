resource "aws_redshift_snapshot_schedule" "nightly" {
  identifier  = "nightly"
  definitions = ["rate(12 hours)"]
}

resource "aws_redshift_snapshot_schedule_association" "nightly" {
  cluster_identifier  = aws_redshift_cluster.reports.id
  schedule_identifier = aws_redshift_snapshot_schedule.nightly.id
}
