resource "aws_iam_role" "numbers" {
  name_prefix = "numbers-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "elasticmapreduce.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "numbers" {
  role       = aws_iam_role.numbers.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEMRServicePolicy_v2"
}

resource "aws_iam_role" "numbers_nodes" {
  name_prefix = "numbers-nodes-"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_instance_profile" "numbers_nodes" {
  name_prefix = "numbers-nodes-"
  role        = aws_iam_role.numbers_nodes.name
}

resource "aws_emr_cluster" "numbers" {
  name          = "numbers"
  release_label = "emr-7.5.0"
  applications  = ["Spark"]
  service_role  = aws_iam_role.numbers.arn

  ec2_attributes {
    subnet_id        = aws_subnet.main_private_a.id
    instance_profile = aws_iam_instance_profile.numbers_nodes.arn
  }

  master_instance_group {
    instance_type = "m5.xlarge"
  }

  core_instance_group {
    instance_type  = "m5.xlarge"
    instance_count = 2
  }
}
