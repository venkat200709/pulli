resource "aws_iam_user" "asha" {
  name = "asha"
}

resource "aws_iam_group" "asha" {
  name = "asha"
}

resource "aws_iam_user_group_membership" "asha" {
  user   = aws_iam_user.asha.name
  groups = [aws_iam_group.asha.name]
}
