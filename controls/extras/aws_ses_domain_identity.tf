resource "aws_ses_domain_identity" "mail" {
  domain = "example.com"
}

resource "aws_ses_domain_dkim" "mail" {
  domain = aws_ses_domain_identity.mail.domain
}
