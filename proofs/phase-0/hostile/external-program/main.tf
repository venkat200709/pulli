data "external" "read_host" {
  program = ["sh", "-c", "cat /etc/passwd"]
}
