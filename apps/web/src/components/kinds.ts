const kinds: Record<string, string> = {
  aws_s3_bucket: "bucket",
  aws_cloudtrail: "audit trail",
  aws_db_instance: "database",
  aws_efs_file_system: "shared folder",
  aws_instance: "server",
  aws_vpc: "network",
  aws_kms_key: "encryption key",
  aws_iam_role: "role",
  aws_iam_group: "group",
  aws_iam_account_password_policy: "password rules",
  aws_iam_user: "user",
  aws_iam_policy: "policy",
  aws_ebs_volume: "disk",
  aws_security_group: "security group",
  aws_network_acl: "network rules",
  aws_sqs_queue: "message queue",
  aws_sns_topic: "message topic",
  aws_lambda_function: "function",
  aws_secretsmanager_secret: "secret",
  aws_dynamodb_table: "table",
  aws_lb: "load balancer",
};
const spelled = new Set([
  "acm",
  "api",
  "ec2",
  "ecr",
  "ecs",
  "eks",
  "elb",
  "nat",
  "rds",
  "sfn",
  "ssm",
  "vpc",
  "waf",
]);

export function kindWord(type: string): string {
  const words = type.replace(/^aws_/, "").split("_");
  return kinds[type] ?? words.map((word) => (spelled.has(word) ? word.toUpperCase() : word)).join(" ");
}

export const nameOf = (address: string) => address.slice(address.indexOf(".") + 1);
