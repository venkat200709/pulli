resource "aws_ebs_snapshot" "before_update" {
  volume_id = aws_ebs_volume.data.id
}
