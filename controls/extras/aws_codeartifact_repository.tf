resource "aws_codeartifact_domain" "packages" {
  domain = "packages"
}

resource "aws_codeartifact_repository" "packages" {
  repository = "packages"
  domain     = aws_codeartifact_domain.packages.domain
}
