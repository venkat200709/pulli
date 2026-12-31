import re

ATTACHMENT = "aws_iam_role_policy_attachment"
SERVICE_ROLES = {
    "AWSAppRunnerServicePolicyForECRAccess",
    "AWSBackupServiceRolePolicyForBackup",
    "AWSBackupServiceRolePolicyForRestores",
    "AWSBatchServiceRole",
    "AWSGlueServiceRole",
    "AWSLambdaBasicExecutionRole",
    "AWSLambdaDynamoDBExecutionRole",
    "AWSLambdaKinesisExecutionRole",
    "AWSLambdaSQSQueueExecutionRole",
    "AWSLambdaVPCAccessExecutionRole",
    "AmazonAPIGatewayPushToCloudWatchLogs",
    "AmazonDMSCloudWatchLogsRole",
    "AmazonDMSVPCManagementRole",
    "AmazonECSTaskExecutionRolePolicy",
    "AmazonRDSEnhancedMonitoringRole",
}
OTHERS = {
    "AWSElasticBeanstalkMulticontainerDocker",
    "AWSElasticBeanstalkWebTier",
    "AWSElasticBeanstalkWorkerTier",
    "AWSXRayDaemonWriteAccess",
    "AmazonDynamoDBReadOnlyAccess",
    "AmazonEC2ContainerRegistryPullOnly",
    "AmazonEC2ContainerRegistryReadOnly",
    "AmazonEC2ReadOnlyAccess",
    "AmazonEKSClusterPolicy",
    "AmazonEKSFargatePodExecutionRolePolicy",
    "AmazonEKSVPCResourceController",
    "AmazonEKSWorkerNodePolicy",
    "AmazonEKS_CNI_Policy",
    "AmazonRDSReadOnlyAccess",
    "AmazonS3ReadOnlyAccess",
    "AmazonSNSReadOnlyAccess",
    "AmazonSQSReadOnlyAccess",
    "AmazonSSMManagedInstanceCore",
    "AmazonSSMReadOnlyAccess",
    "CloudWatchAgentServerPolicy",
    "CloudWatchLogsReadOnlyAccess",
    "CloudWatchReadOnlyAccess",
}


def _squeezed(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def policies_in(request: str) -> list[str]:
    said = _squeezed(request)
    found: dict[str, int] = {}
    for name in SERVICE_ROLES | OTHERS:
        at = said.find(_squeezed(re.sub(r"^(?:Amazon|AWS)", "", name)))
        if at >= 0:
            found[name] = at
    return sorted(found, key=lambda name: found[name])


def attachment(label: str, policy: str, role: str) -> str | None:
    if policy not in SERVICE_ROLES | OTHERS:
        return None
    path = f"service-role/{policy}" if policy in SERVICE_ROLES else policy
    return (
        f'resource "{ATTACHMENT}" "{label}" {{\n'
        f"  role       = aws_iam_role.{role}.name\n"
        f'  policy_arn = "arn:aws:iam::aws:policy/{path}"\n'
        "}"
    )
