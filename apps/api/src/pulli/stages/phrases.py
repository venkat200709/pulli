import re
from collections.abc import Iterable

from pulli import hcl
from pulli.intent import AskedSetting, Extra
from pulli.stages.purposes import LOGS, days_kept, meant

DATABASE, RECORD = "aws_db_instance", "aws_route53_record"
SETTINGS: tuple[tuple[str, str, str, str], ...] = (
    (DATABASE, "apply_immediately", "true", r"appl(?:y|ied|ies) (?:\w+ )?immediately|immediately appl(?:y|ied)"),
    (DATABASE, "instance_class", '"db.r6g.large"', r"memory[- ]optimi[sz]ed"),
)
ALARM = "aws_cloudwatch_metric_alarm"
CACHE, CACHE_GROUP = "aws_elasticache_cluster", "aws_elasticache_replication_group"
RUNS_CONTAINERS = r"\bapp ?runner\b|\b(?:aws|amazon) batch\b|\bkubernetes\b|\beks\b"
REDIS, NOT_REDIS = r"\b(redis|valkey)\b", r"\bmemcached\b|\belasticache_cluster\b|\b(?:elasti)?cache cluster\b"
GROWS = (
    r"\bstorage auto[- ]?scal\w*|\bauto[- ]?scal\w* (?:of |the |its )*storage|\bstorage (?:that )?(?:grows|scales)\b"
)
SIZE = r"\b(\d{1,5})\s?(?:gb|gib|gigabytes?)\b"
SMALLEST, GROUP = 100, r"\bauto[- ]?scaling groups?\b|\bautoscaled? (?:servers?|instances?)\b"
KINDS: tuple[tuple[str, str, str], ...] = (
    (
        "aws_redshift_event_subscription",
        r"\bredshift\b",
        r"\bnotif\w*[^.;]{0,40}\bevents?\b|\bevents?\b[^.;]{0,20}\bnotif",
    ),
    ("aws_db_event_subscription", r"\brds\b", r"\bnotif\w*[^.;]{0,40}\bevents?\b|\bevents?\b[^.;]{0,20}\bnotif"),
    ("aws_lightsail_disk", r"\blightsail\b", r"\b(?:disks?|storage|volumes?)\b"),
    ("aws_lightsail_static_ip", r"\blightsail\b", r"\bstatic (?:\w+ )?ip\b"),
    ("aws_glacier_vault", r"\bglacier\b", r"\bvaults?\b"),
    ("aws_glacier_vault_lock", r"\bglacier\b", r"\bvault[ _]lock|\block\w* (?:the |a )?(?:vault|policy)"),
)
BY_NAME = {
    "aws_accessanalyzer_analyzer": r"access analy[sz]er",
    "aws_amplify_app": r"aws amplify|amplify (?:app|hosting|project|site)",
    "aws_apprunner_service": r"app ?runner",
    "aws_appsync_graphql_api": r"app ?sync|graphql api",
    "aws_batch_job_definition": r"(?:aws|amazon) batch",
    "aws_batch_job_queue": r"(?:aws|amazon) batch(?! job def)",
    "aws_budgets_budget": r"(?:monthly|yearly|cost|spending|aws) budgets?|budgets? (?:that|which|alerts?|alarms?)",
    "aws_codeartifact_repository": r"code ?artifact",
    "aws_dms_replication_instance": r"dms|database migration service",
    "aws_emrserverless_application": r"emr serverless",
    "aws_fsx_lustre_file_system": r"lustre",
    "aws_globalaccelerator_accelerator": r"global accelerator",
    "aws_glue_workflow": r"glue workflow",
    "aws_grafana_workspace": r"(?:aws|amazon|managed) grafana|grafana workspace",
    "aws_guardduty_detector": r"guard ?duty",
    "aws_inspector2_enabler": r"(?:aws|amazon) inspector|(?<=and )inspector|inspector (?:scans?|for)",
    "aws_kendra_index": r"kendra",
    "aws_macie2_account": r"macie",
    "aws_mwaa_environment": r"mwaa|airflow",
    "aws_networkfirewall_firewall": r"network firewall",
    "aws_prometheus_workspace": r"(?:aws|amazon|managed) prometheus|prometheus workspace",
    "aws_securityhub_account": r"security ?hub",
    "aws_transfer_server": r"s?ftps? server|transfer family",
}
ONLY_USED = r"\b(?:may|can|could|able to|allowed to|reads?|writes?|access(?! analy)|policy|permissions?)\b"
COPIES = (
    r"\breplicat(?:e[sd]?|ing|ion)\b(?! (?:group|instance|slot|task))|\bcop(?:y|ies) [^.;]{0,60}\bbucket (?:in)?to\b"
)
PASSES = r"above|over|exceeds?|more than|reach(?:es)?|higher|passes"
TOO_HIGH = rf"\b(?:cpu|processor)\b[^.;]{{0,50}}\b(?:{PASSES})\s+(\d{{1,2}})\s?(?:%|percent)"
TELLS = r"\b(?:e-?mails?|mails?|alert\w*|alarms?|notif\w+|tells?|warn\w*|text me|messages?)\b"
FUNCTIONS, FAILS = r"\b(?:lambdas?|functions?)\b", r"\b(?:fail(?:s|ed|ures?)?|errors?|crash(?:es|ed)?)\b"
FAILURES = {
    "namespace": '"AWS/Lambda"',
    "metric_name": '"Errors"',
    "statistic": '"Sum"',
    "threshold": "0",
    "evaluation_periods": "1",
    "treat_missing_data": '"notBreaching"',
}
ALONE = r"\b(?:elastic|static(?: public)?|fixed(?: public)?) ipv?4?s?(?: address)?\b"
NOT_ALONE = r"\b(?:nat|lightsail|accelerator|load[ -]?balancer|allocation|without|no)\b"
OF_TYPE = r"\b(TXT|CNAME|MX|AAAA|CAA|SRV)\b(?: ?records?)?"
TEXT_OF_IT = r"\b(?:value|string|text|content|verification)\b[^\"“.;]{0,40}[\"“]([^\"”]{1,200})[\"”]"


def kinds_said(request: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for kind, service, words in KINDS:
        said = re.search(words, request, re.IGNORECASE)
        if said and re.search(service, request, re.IGNORECASE):
            found.append((kind, said[0][:200]))
    if (said := re.search(TOO_HIGH, request, re.IGNORECASE)) and re.search(TELLS, request, re.IGNORECASE):
        found += [(ALARM, said[0][:200]), ("aws_sns_topic", said[0][:200])]
    if _fails(request):
        found += [(ALARM, "tells about failures"), ("aws_sns_topic", "tells about failures")]
    if (said := re.search(ALONE, request, re.IGNORECASE)) and not re.search(NOT_ALONE, request, re.IGNORECASE):
        found.append(("aws_eip", said[0]))
    if (said := re.search(COPIES, request, re.IGNORECASE)) and re.search(r"\bbuckets?\b", request, re.IGNORECASE):
        found.append(("aws_s3_bucket_replication_configuration", said[0][:200]))
    for kind, words in BY_NAME.items():
        said = re.search(rf"\b(?:{words})\b", request, re.IGNORECASE)
        before = re.split(r"[.;!?\n]", request[: said.start()])[-1] if said else ""
        if said and not re.search(ONLY_USED, before, re.IGNORECASE):
            found.append((kind, said[0]))
    known = {kind for kind, _ in found}
    return [*found, *(item for item in meant(request) if item[0] not in known)]


def _fails(request: str) -> bool:
    return any(
        all(re.search(words, part, re.IGNORECASE) for words in (FUNCTIONS, FAILS, TELLS))
        for part in re.split(r"[.;\n]", request)
    )


def is_a_redis_group(request: str) -> bool:
    return bool(re.search(REDIS, request, re.IGNORECASE)) and not re.search(NOT_REDIS, request, re.IGNORECASE)


def _engine(request: str, home: str) -> list[AskedSetting]:
    kind, said = home.split(".")[0], re.search(REDIS, request, re.IGNORECASE)
    if said is None or kind not in {CACHE, CACHE_GROUP} or re.search(r"\bmemcached\b", request, re.IGNORECASE):
        return []
    alone = {"num_cache_nodes": "1", "port": "6379", "snapshot_retention_limit": "7"} if kind == CACHE else {}
    values = {"engine": hcl.quoted(said[1].lower()), **alone}
    return [AskedSetting(address=home, setting=name, value=value, asked=said[1]) for name, value in values.items()]


def settings_said(request: str, homes: Iterable[str]) -> list[AskedSetting]:
    found: list[AskedSetting] = []
    for home in homes:
        kind = home.split(".")[0]
        for other, name, value, words in SETTINGS:
            if kind == other and (said := re.search(words, request, re.IGNORECASE)):
                found.append(AskedSetting(address=home, setting=name, value=value, asked=said[0]))
        found += _engine(request, home)
        if kind == ALARM and _fails(request) and not re.search(TOO_HIGH, request, re.IGNORECASE):
            found += [
                AskedSetting(address=home, setting=name, value=value, asked="tells about failures")
                for name, value in FAILURES.items()
            ]
        if kind == "aws_cloudwatch_metric_alarm" and (said := re.search(TOO_HIGH, request, re.IGNORECASE)):
            found.append(AskedSetting(address=home, setting="threshold", value=said[1], asked=said[0]))
        if kind == LOGS and LOGS in dict(meant(request)) and (days := days_kept(request)):
            found.append(
                AskedSetting(address=home, setting="retention_in_days", value=str(days), asked="kept for long")
            )
        if kind == DATABASE and (said := re.search(GROWS, request, re.IGNORECASE)):
            most = max([SMALLEST, *(2 * int(size) for size in re.findall(SIZE, request, re.IGNORECASE))])
            found.append(AskedSetting(address=home, setting="max_allocated_storage", value=str(most), asked=said[0]))
        if kind == RECORD and (said := re.search(OF_TYPE, request)):
            found.append(AskedSetting(address=home, setting="type", value=hcl.quoted(said[1]), asked=said[0]))
            if said[1] == "TXT" and (text := re.search(TEXT_OF_IT, request, re.IGNORECASE)):
                value = f"[{hcl.quoted(text[1])}]"
                found.append(AskedSetting(address=home, setting="records", value=value, asked=text[0][:200]))
    return found


def misheard(request: str, extra: Extra) -> bool:
    if extra.type.startswith("aws_ecs_") and re.search(RUNS_CONTAINERS, request, re.IGNORECASE):
        return re.search(r"\becs\b|\belastic container service\b", request, re.IGNORECASE) is None
    return (
        extra.type.startswith("aws_autoscaling")
        and re.search(GROWS, request, re.IGNORECASE) is not None
        and not re.search(GROUP, request, re.IGNORECASE)
    )
