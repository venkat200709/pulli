resource "aws_ssm_document" "patch" {
  name            = "patch"
  document_type   = "Command"
  document_format = "YAML"

  content = yamlencode({
    schemaVersion = "2.2"
    description   = "Installs the newest packages"
    mainSteps = [{
      action = "aws:runShellScript"
      name   = "install"
      inputs = { runCommand = ["dnf upgrade -y"] }
    }]
  })
}
