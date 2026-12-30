resource "aws_db_instance" "copy" {
  identifier_prefix          = "copy-"
  replicate_source_db        = aws_db_instance.orders.identifier
  instance_class             = "db.t4g.micro"
  publicly_accessible        = false
  storage_encrypted          = true
  multi_az                   = true
  auto_minor_version_upgrade = true
  deletion_protection        = true
  skip_final_snapshot        = true
}
