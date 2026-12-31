import re

SAID = {
    "eks-fargate-pods": r"fargate profiles?|fargate pods?",
    "pods.eks": r"pod identity|eks pods?",
    "eks": r"eks|kubernetes",
    "ecs-tasks": r"ecs|fargate tasks?|containers?",
    "lambda": r"lambda|functions?",
    "codebuild": r"code ?build",
    "codepipeline": r"code ?pipeline",
    "codedeploy": r"code ?deploy",
    "sagemaker": r"sage ?maker|notebook",
    "glue": r"glue",
    "firehose": r"firehose",
    "kinesisanalytics": r"kinesis (?:data )?analytics|flink",
    "states": r"step functions?|state machines?",
    "scheduler": r"eventbridge scheduler",
    "events": r"eventbridge",
    "dax": r"dax",
    "redshift": r"redshift",
    "backup": r"aws backup",
    "transfer": r"transfer family",
    "appsync": r"appsync",
    "apigateway": r"api gateway",
    "lexv2": r"lex",
    "dms": r"dms|database migration",
}
OF_KIND = {
    "cloudwatch_event": "events",
    "ecs": "ecs-tasks",
    "eks_fargate": "eks-fargate-pods",
    "eks_node": "ec2",
    "eks_pod_identity": "pods.eks",
    "iam_instance_profile": "ec2",
    "instance": "ec2",
    "kinesis_firehose": "firehose",
    "kinesisanalyticsv2": "kinesisanalytics",
    "kinesis_analytics": "kinesisanalytics",
    "launch": "ec2",
    "lexv2models": "lexv2",
    "msk": "kafkaconnect",
    "opensearch": "es",
    "sfn": "states",
}
SERVER = r"\bec2\b|\bservers?\b|\binstances?\b"
PRINCIPAL = r"\b((?:[a-z0-9-]+\.)+amazonaws\.com)\b"


def of_kind(kind: str) -> str:
    name = kind.removeprefix("aws_")
    found = max((item for item in OF_KIND if name.startswith(item)), key=len, default=None)
    return f"{OF_KIND[found] if found else name.split('_')[0]}.amazonaws.com"


def in_request(request: str) -> str | None:
    if named := re.search(PRINCIPAL, request):
        return named[1]
    about = [part for part in re.split(r"[.;!?](?=\s|$)|\n", request) if re.search(r"\broles?\b", part, re.IGNORECASE)]
    text = " ".join(about)
    if re.search(SERVER, text, re.IGNORECASE):
        return None
    found = (name for name, words in SAID.items() if re.search(rf"\b(?:{words})\b", text, re.IGNORECASE))
    return next((f"{name}.amazonaws.com" for name in found), None)
