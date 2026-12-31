resource "aws_key_pair" "admin" {
  key_name   = "admin"
  public_key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIJ1replaceThisWithYourOwnPublicKey0000000000 you@example.com"
}
