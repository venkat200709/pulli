data "aws_iam_policy_document" "archive" {
  statement {
    sid       = "KeepForAYear"
    effect    = "Deny"
    actions   = ["glacier:DeleteArchive"]
    resources = [aws_glacier_vault.archive.arn]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "NumericLessThan"
      variable = "glacier:ArchiveAgeInDays"
      values   = ["365"]
    }
  }
}

resource "aws_glacier_vault_lock" "archive" {
  vault_name    = aws_glacier_vault.archive.name
  complete_lock = false
  policy        = data.aws_iam_policy_document.archive.json
}
