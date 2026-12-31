import re
from collections.abc import Iterable, Sequence
from functools import partial
from itertools import chain, count
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from pulli import hcl, trust
from pulli.events import IntentAsked, IntentOutside, IntentRead
from pulli.intent import (
    Assumption,
    Bucket,
    Choice,
    Database,
    Engine,
    Extra,
    Folder,
    Group,
    IntentSpec,
    Key,
    Network,
    Outside,
    PasswordPolicy,
    Question,
    Required,
    Role,
    Sensitivity,
    Server,
    Trail,
)
from pulli.library import Library
from pulli.models.base import Model, ModelUnavailable
from pulli.prompting import ask, prompt, quoted, total
from pulli.stages import details, naming
from pulli.stages.exact import with_exact_names
from pulli.stages.extend import REACHED_BY, RECORD
from pulli.stages.inside import goes_inside
from pulli.stages.notice import MOST_KINDS, Beyond, notice, planned
from pulli.stages.phrases import CACHE, ONLY_USED, kinds_said
from pulli.stages.purposes import gaps, keeps_a_secret
from pulli.stages.wiring import SCHEDULE, needs_a_schedule
from pulli.wishes import FILLERS

PLACES = {
    "ap-northeast-1": "tokyo|japan",
    "ap-northeast-2": "seoul|korea",
    "ap-south-1": "mumbai|india",
    "ap-south-2": "hyderabad",
    "ap-southeast-1": "singapore",
    "ap-southeast-2": "sydney|australia",
    "ca-central-1": "montreal|canada",
    "eu-central-1": "frankfurt|germany",
    "eu-north-1": "stockholm|sweden",
    "eu-west-1": "ireland|dublin",
    "eu-west-2": "london|united kingdom|uk",
    "eu-west-3": "paris|france",
    "sa-east-1": "sao paulo|são paulo|brazil",
    "us-east-1": "virginia",
    "us-east-2": "ohio",
    "us-west-1": "california",
    "us-west-2": "oregon",
}
BUILT = {
    "server": r"ec2|servers?|(?<!static )web ?sites?|web ?apps?|virtual machines?|vms?|instances?|machines?|hosts?|"
    "bastion",
    "database": r"relational|postgres\w*|(?:my)?sql|mariadb|rds|databases?|db",
    "network": "vpcs?|networks?|subnets?",
    "shared_folder": "efs|nfs|file ?systems?|folders?|drives?|shar(?:ed?|ing) (?:the )?(?:files?|storage)",
    "audit_trail": "cloudtrail|audit(?:ing|ed)?|trails?|api (?:calls?|activity)|who did what",
    "encryption_key": "kms|keys?",
    "role": "roles?|permissions?|rights|access",
    "group": "".join(f"(?<!{word} )" for word in details.NOT_PEOPLE)
    + "groups?|teams?|people|staff|colleagues|analysts|developers|engineers",
    "password_policy": "passwords?",
}
NOT_TESTED = {
    "a function": "lambda|functions?|serverless (?:functions?|code|apps?|applications?)",
    "a queue": "sqs|queues?|rabbitmq",
    "a topic": "sns|topics?",
    "a stream": "kafka|kinesis",
    "a content delivery network": "cloudfront|cdn|static (?:web)?sites?",
    "a load balancer": "load balancers?|alb|nlb",
    "containers": "containers?|docker|ecs|eks|fargate|kubernetes|k8s",
    "a cache": "redis|memcached|elasticache|cache",
    "a search index": "opensearch|elasticsearch",
    "an API gateway": "api gateway",
    "a VPN": "vpn",
    "a data warehouse": "redshift|data warehouse",
}
WHAT_IT_HOLDS = {"content", "data", "details", "entries", "items", "output", "records", "result", "results"}
VAGUE = {"app", "application", "infrastructure", "project", "service", "site", "stack", "system", "web", "website"}
LIGHTSAIL = "lightsail"
NOT_A_SERVER = {
    "a Lightsail instance": (LIGHTSAIL, "ec2"),
    "an Elastic Beanstalk environment": ("beanstalk", "ec2|servers?"),
}
AURORA = r"aurora|(?:rds|(?:db|database)) clusters?|multi-az (?:db )?clusters?"
EXTRAS = {
    "a function": "lambda",
    "a queue": "sqs|mq|batch|media_convert",
    "a topic": "sns|msk|iot",
    "a stream": "kinesis|msk",
    "a content delivery network": "cloudfront",
    "a load balancer": "lb|elb|alb",
    "containers": "ecs|eks|ecr|apprunner|batch|lightsail_container",
    "a cache": "elasticache|memorydb|dax",
    "a search index": "opensearch|elasticsearch|cloudsearch",
    "an API gateway": "api_gateway|apigatewayv2",
    "a VPN": "vpn|ec2_client_vpn|customer_gateway",
    "a data warehouse": "redshift|redshiftserverless",
    "a DynamoDB table": "dynamodb",
    "an Aurora cluster": "rds_cluster",
    "a MongoDB database": "docdb",
    "a read replica": "db_instance",
    "its users": "iam_user",
    "a NAT gateway": "nat_gateway",
    "a Lightsail instance": "lightsail_instance",
    "an Elastic Beanstalk environment": "elastic_beanstalk",
    "a lock on the files": "s3_bucket_object_lock_configuration",
    "CloudWatch Logs": "cloudwatch_log_group",
    "a security group of its own": "security_group",
    "a trail in CloudTrail": "cloudtrail",
    "a secret that changes by itself": "secretsmanager_secret_rotation",
}
LIKELY = {
    "a read replica": ("aws_db_instance",),
    "its users": ("aws_iam_user", "aws_iam_group_membership"),
    "a NAT gateway": ("aws_nat_gateway",),
    "a lock on the files": ("aws_s3_bucket_object_lock_configuration",),
    "CloudWatch Logs": ("aws_cloudwatch_log_group",),
    "a security group of its own": ("aws_security_group",),
    "a trail in CloudTrail": ("aws_cloudtrail",),
}
SURE = {
    "aws_apigatewayv2_api": "api gateway",
    "aws_cloudfront_distribution": "cloudfront|cdn",
    "aws_docdb_cluster": "documentdb|mongo(?:db)?",
    "aws_dynamodb_table": "dynamodb",
    "aws_ecs_cluster": "ecs|fargate",
    "aws_eks_cluster": "eks|kubernetes|k8s",
    "aws_elastic_beanstalk_environment": "elastic beanstalk environments?",
    "aws_elasticache_cluster": "memcached",
    "aws_elasticache_replication_group": "redis|valkey|elasticache",
    "aws_kinesis_firehose_delivery_stream": "firehose",
    "aws_kinesis_stream": "kinesis(?! (?:data )?firehose)",
    "aws_lambda_function": "lambda",
    "aws_lb": "load balancers?|alb|nlb",
    "aws_lightsail_instance": LIGHTSAIL,
    "aws_nat_gateway": "nat (?:gateways?|gw)",
    "aws_opensearch_domain": "opensearch|elasticsearch",
    "aws_rds_cluster": AURORA,
    "aws_redshift_cluster": "redshift",
    "aws_sns_topic": "sns",
    "aws_sqs_queue": "sqs|queues?",
}
OTHER_ENGINES = {
    "a DynamoDB table": "dynamodb",
    "an Aurora cluster": AURORA,
    "an Oracle database": "oracle",
    "a SQL Server database": "sql server|mssql",
    "a MongoDB database": "mongo(?:db)?|documentdb",
}
ENGINES: dict[Engine, str] = {"postgres": r"postgres\w*", "mysql": "mysql", "mariadb": "mariadb"}
ENCRYPTED = r"own[^.,;]{0,20} key|encrypt[^.;]*\bkeys?\b|customer[- ]managed"
ACCESS_LOGS = (
    r"(?:s3|bucket|server) (?:server )?access logs?\b|(?:s3|bucket) logging\b|"
    r"logging (?:resource |configuration )?(?:for|of|on) [^.;]{0,30}\bbucket"
)
ANOTHER_BUCKET = r"\b(?:another|second|separate|different)\s+(?:[\w-]+\s+){0,2}bucket\b"
RECORDS = r"trails?\b|audit|cloudtrail|api (?:calls?|activity)"
WEB = r"web|sites?\b|https?\b|public|internet|visitors|online|browser"
FIXED_ADDRESS = r"(?:elastic|public|(?:static|fixed)(?: public)?) ipv?4?s?"
NO_ADDRESS = rf"(?:no|not|without|never)\b(?:\W+\w+){{0,4}}?\W+{FIXED_ADDRESS}|private|internal|nat"
REMOTE = r"ssh|rdp|remote (?:desktop|work|access|login)"
NAMED_SERVICES = {
    "aws_backup_plan": "backup",
    "aws_cloudwatch_event_rule": "eventbridge",
    "aws_codebuild_project": "code ?build",
    "aws_codepipeline": "code ?pipeline",
    "aws_cognito_user_pool": "cognito",
    "aws_ecr_repository": "ecr",
    "aws_kinesis_firehose_delivery_stream": "(?:kinesis )?(?:data )?firehose",
    "aws_neptune_cluster": "neptune",
    "aws_route53_zone": "route ?53",
    "aws_secretsmanager_secret": "secrets manager",
    "aws_sfn_state_machine": "step functions",
    "aws_wafv2_web_acl": "waf",
}
ROUTE_53, NO_ZONE = r"\broute ?53\b", r"resolver|existing (?:hosted )?zone"
IN_ROUTE_53 = {
    "aws_route53_zone": r"\b(?:domains?|zones?|dns|records?)\b",
    "aws_route53_record": (
        r"\brecords?|\balias|\b(?:txt|cname|aaaa)\b|"
        r"\b(?:direct|point|rout)(?:s|ing|e|es)? (?:\w+ ){0,3}(?:traffic|domain|to)\b"
    ),
}
USING = r"(?:using|with|via|through|on)\s+(?:(?:aws|amazon)\s+)?|\b(?:aws|amazon)\s+"
REMOTE_PORTS, WEB_PORTS = {22, 3389}, {80, 443}
REMOTE_CLOSED = "CIS lets nobody on the internet reach SSH or remote desktop, so the server stays closed."
VERSIONS = r"version|history|undo|previous|restor|recover|roll ?back|overwrit"
KEPT = r"(?:never|nothing|not|don't|no)\b[^.,;]*\b(?:delet|expir|remov)|forever\b|indefinitely\b|permanently\b"
KEPT_PRIVATE = r"private\s+(?:[\w-]+\s+){0,2}(?:buckets?|storage|files?)\b"
PRIVATE_MATTERS = (
    "students?|pupils?|marks|grades?|exams?|invoices?|payments?|payroll|salar(?:y|ies)|tax|bank|financ|medical|patients?|health|passports?|identity|"
    "personal|legal|contracts?|confidential|sensitive"
)
MADE = (
    r"\b(?:create|make|set up|build|add|need|want|provision|deploy)\s+(?:me\s+|us\s+)?"
    r"(?:the|this|that|our|my|its|their)\s+(?:[\w-]+\s+){0,3}?buckets?\b"
)
NOT_A_NAME = {"the", "and", "plus", "for", "with", "that", "this", "our", "one", "two", "from", "which", "where"}
EXISTING = r"\b(?:the|this|that|our|my|its|their|existing)\s+(?:[\w-]+\s+){0,3}?buckets?\b"
BUCKET_NAME = r"[a-z0-9][a-z0-9.-]*[a-z0-9]"
BESIDE_BUCKET = (
    rf"\bbuckets?\s+(?:(?:named|called)\s+)?[\"'`]?({BUCKET_NAME})",
    rf"({BUCKET_NAME})[\"'`]?\s+buckets?\b",
)
PERIOD = r"\b(?:day|week|month|year)s?\b"
CONFIDENTIAL_BECAUSE = "This sounds like personal or business records."
INTERNAL_BECAUSE = "Nothing in the request sounds personal or financial."
EXPOSURE = Question(
    id="exposure",
    text="Should people on the internet be able to read these files without signing in?",
    choices=(
        Choice(id="private", label="No, keep them private"),
        Choice(id="public", label="Yes, anyone can read them"),
    ),
)
PUBLIC = Outside(
    needs=("a content delivery network",),
    message=(
        "Files that anyone can read need a content delivery network in front of a private bucket. "
        "Pulli does not build that yet. Ask for private storage to continue."
    ),
)
NOTHING = Outside(
    needs=(),
    message=(
        "This does not say what to build. Name the parts, such as a bucket, a server or a queue, and say who uses them."
    ),
)
PLACED = (Server, Database, Folder)
STORES = (Bucket, Database, Folder)
BELONG = {
    ("aws_appsync_graphql_api", "dynamodb|dynamodb tables?"): "aws_appsync_datasource",
    ("aws_transfer_server", "buckets?|s3"): "aws_transfer_user",
}
TAKES = r"(?:reads?|reading|process\w*|handl\w*|consum\w*|poll\w*|works? (?:off|through))\b"
FEEDS = (
    rf"\b{TAKES}(?:(?!\b(?:and|sends?|writes?|puts?|to)\b)[^.;,]){{0,40}}\b(?:queue|sqs)\b|"
    rf"\b(?:queue|sqs)\b[^.;]{{0,40}}\b(?:lambda|function)\b[^.;]{{0,20}}\b{TAKES}|"
    r"\b(?:queue|sqs)\b[^.;]{0,30}\b(?:triggers?|invokes?|starts?|feeds?)\b"
)
SENDS_FILES = r"\bs?ftps?\b"
FUNCTION, QUEUE, FED = "aws_lambda_function", "aws_sqs_queue", "aws_lambda_event_source_mapping"
ZONE, COMPANIONS = "aws_route53_zone", {"aws_iam_role", "aws_security_group"}
NETWORK_ADDED = "Something in this stack needs a network, so Pulli adds its own tested one."
STORES_FILES = "The request names a server and a bucket, so the server may read and write the files in it."
EVERY_SERVER = "You did not say which servers use it."
AGAINST_CHECKS = (
    (Database, r"(?:one|single|1)[ -](?:availability[ -])?(?:zone|az)", "one zone"),
    (
        Database,
        r"eas(?:y|ily)\b[^.,;]{0,12}\b(?:delet|remov|destroy)\w*|(?:delet|remov|destroy)\w* easily|"
        r"(?:no|without) delet(?:e|ion) protection",
        "easy deletion",
    ),
    (STORES, r"(?:no|without) encryption(?! keys?)", "no encryption"),
    (Bucket, r"aes[- ]?256|sse-s3", "AES256 instead of a KMS key"),
)
DENIED = r"(?:\bnot|n't|\bnever)\b[^.,;]*$"
MOST, MOST_DAYS = 8, 36500
ACCOUNT_WIDE = "account"
NOTHING_BEYOND = Beyond()
TOO_MANY = Outside(
    needs=(),
    message=f"This asks for more than {MOST} things at once. Ask for them in smaller stacks, one after the other.",
)


class Storage(BaseModel):
    name: str
    purpose: str
    keeps_old_versions: bool | None
    deletes_after_days: int | None
    read_by_accounts: list[str]


class Thing(BaseModel):
    kind: Literal[
        "server",
        "database",
        "network",
        "shared_folder",
        "audit_trail",
        "encryption_key",
        "role",
        "group",
        "password_policy",
        "something_else",
    ]
    name: str
    purpose: str
    open_to_internet: bool


class Reading(BaseModel):
    stack_name: str
    buckets: list[Storage]
    others: list[Thing]
    readers: Literal["everyone", "named_others", "only_us", "not_said"]
    sensitivity: Literal["internal", "confidential"]


def _slug(text: str, joiner: str, limit: int) -> str:
    words = re.sub(r"[^a-z0-9]+", joiner, text.lower()).strip(joiner)
    return re.sub(r"^[0-9_-]+", "", words)[:limit].strip(joiner)


def _says(request: str, pattern: str) -> bool:
    return re.search(rf"\b(?:{pattern})", request, re.IGNORECASE) is not None


def region_in(request: str) -> str | None:
    if code := re.search(r"\b((?:us|eu|ap|sa|ca|me|af|il|mx)-[a-z]+(?:-[a-z]+)?)-?(\d)\b", request.lower()):
        return f"{code[1]}-{code[2]}"
    return next((code for code, names in PLACES.items() if _says(request, rf"(?:{names})\b")), None)


def _word(request: str, words: str) -> bool:
    return _says(request, rf"(?:{words})\b")


def _beyond(request: str, thing: Thing) -> list[str]:
    said, needs = f"{thing.name} {thing.purpose}".replace("_", " "), list[str]()
    if thing.kind == "database" and (_word(request, AURORA) or not any(map(partial(_word, request), ENGINES.values()))):
        needs += [name for name, words in OTHER_ENGINES.items() if _word(request, words)]
    if thing.kind == "server":
        for name, (words, unless) in NOT_A_SERVER.items():
            if _word(request, words) and not _word(request, unless):
                return [name]
    if thing.kind == "something_else" or not _word(request, BUILT[thing.kind]):
        named = {**NOT_TESTED, **OTHER_ENGINES}
        needs += [name for name, words in named.items() if _word(request, words) and _word(said, words)]
    return needs


def _not_built(request: str, things: list[Thing]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(name for thing in things for name in _beyond(request, thing)))


def _refused(request: str, built: tuple[Required, ...]) -> list[str]:
    built = tuple(part for part in built if not (isinstance(part, Bucket) and part.receives_access_logs))
    asked = (
        (kind, re.search(rf"\b(?:{words})\b", request, re.IGNORECASE), name) for kind, words, name in AGAINST_CHECKS
    )
    return [
        name
        for kind, found, name in asked
        if found
        and any(isinstance(part, kind) for part in built)
        and not re.search(DENIED, request[: found.start()], re.IGNORECASE)
    ]


def _as_said(request: str, name: str) -> str:
    patterns = [words for words in (*BUILT.values(), *NOT_TESTED.values()) if _word(request, words)]
    kept = [
        word
        for word in name.split()
        if word not in FILLERS | WHAT_IT_HOLDS
        and (
            _word(request, rf"{re.escape(word.removesuffix('s'))}s?")
            or any(re.fullmatch(words, word) for words in patterns)
        )
    ]
    return " ".join(kept) if set(kept) - VAGUE else ""


def _left_out(
    request: str, things: list[Thing], built: tuple[Required, ...], needs: tuple[str, ...]
) -> tuple[str, ...]:
    dropped = [item for item in things if item.kind == "something_else" or not _word(request, BUILT[item.kind])]
    others = [re.sub(r"[_\W]+", " ", item.name).strip().lower() for item in dropped]
    known = {word for part in built for word in f"{part.name} {part.purpose}".replace("_", " ").lower().split()}
    if any(isinstance(part, Bucket) and part.archives_after_days for part in built):
        known |= {"glacier", "archive"}
    said = [
        _as_said(request, name)
        for name in others
        if any(word not in known and _word(request, re.escape(word)) for word in name.split())
    ]
    known_gaps = [*needs, *gaps(request), *_refused(request, built), *details.not_covered(request, built)]
    covered = " ".join(known_gaps).lower()
    said = [name for name in said if name and not any(word in covered for word in name.split())]
    return tuple(dict.fromkeys(name[:40] for name in (*known_gaps, *said)))[:MOST]


class _Stack:
    def __init__(self, request: str) -> None:
        self.request = request
        self.parts: list[Required] = []
        self.assumed: list[Assumption] = []

    def assume(self, field: str, because: str) -> None:
        self.assumed.append(Assumption(field=field, because=because))

    def name(self, wanted: str, otherwise: str) -> str:
        name = _slug(wanted, "_", 40) or otherwise
        taken = {ACCOUNT_WIDE, *(part.name for part in self.parts)}
        others = (f"{name[:37]}_{number}" for number in count(2))
        return next(item for item in chain((name,), others) if item not in taken)

    def _purpose(self, text: str, name: str) -> str:
        return text.strip()[:120] or name.replace("_", " ")

    def _kept(self, name: str, item: Storage) -> dict[str, Any]:
        versions = bool(item.keeps_old_versions) and _says(self.request, VERSIONS)
        days = item.deletes_after_days if re.search(PERIOD, self.request, re.IGNORECASE) else None
        days = days if days and 1 <= days <= 36500 else None
        if not versions:
            self.assume(f"{name}.keeps_versions", "You did not ask for old versions.")
        if days is None and not _says(self.request, KEPT):
            self.assume(f"{name}.expires_after_days", "You did not say how long to keep files.")
        return {"keeps_versions": versions, "expires_after_days": days}

    def store(self, item: Storage, own_key: bool) -> None:
        name = self.name(item.name, "files")
        accounts = tuple(dict.fromkeys(number for number in item.read_by_accounts if self._account(number)))
        about = f"{item.name} {item.purpose}".replace("_", " ")
        logs = _says(self.request, ACCESS_LOGS) and _says(about, "logs?") and not accounts
        self.parts.append(
            Bucket(
                name=name,
                purpose=self._purpose(item.purpose, name),
                own_key=own_key,
                read_by=accounts,
                receives_access_logs=logs,
                **self._kept(name, item),
            )
        )

    def _account(self, number: str) -> bool:
        return re.fullmatch(r"\d{12}", number) is not None and number in self.request

    def _database(self, name: str, purpose: str, own_key: bool) -> Database:
        named: list[Engine] = [engine for engine, words in ENGINES.items() if _word(self.request, words)]
        if not named:
            self.assume(f"{name}.engine", "You did not name a database engine.")
        fits: list[Engine] = [engine for engine in named if engine in purpose.lower()]
        engine: Engine = "postgres"
        for found in (*fits, *named)[:1]:
            engine = found
        return Database(name=name, purpose=purpose, engine=engine, own_key=own_key)

    def _server(self, name: str, purpose: str, claimed: bool) -> Server:
        address = _word(self.request, FIXED_ADDRESS) and not _word(self.request, NO_ADDRESS)
        opened = address or (claimed and _says(self.request, WEB))
        if address and not claimed:
            self.assume(f"{name}.open_to_internet", "A server with a public address answers HTTPS from the internet.")
        if not opened and _word(self.request, REMOTE):
            self.assume(f"{name}.open_to_internet", REMOTE_CLOSED)
        elif not opened and not _word(self.request, "private|internal"):
            self.assume(f"{name}.open_to_internet", "You did not say that people on the internet use it.")
        return Server(name=name, purpose=purpose, open_to_internet=opened)

    def _network(self, name: str, purpose: str) -> Network:
        asked, alone = details.subnets_in(self.request), details.isolated(self.request)
        return Network(name=name, purpose=purpose, subnets=asked, isolated=alone)

    def _alias(self) -> str | None:
        name = details.alias_in(self.request)
        return None if name is None or name.lower().startswith("aws/") else name[:200]

    def add(self, thing: Thing, own_key: bool, records: Storage | None) -> None:
        name = self.name(thing.name, thing.kind)
        purpose = self._purpose(thing.purpose, name)
        match thing.kind:
            case "server":
                self.parts.append(self._server(name, purpose, thing.open_to_internet))
            case "database":
                self.parts.append(self._database(name, purpose, own_key))
            case "shared_folder":
                self.parts.append(Folder(name=name, purpose=purpose, own_key=own_key))
            case "network":
                self.parts.append(self._network(name, purpose))
            case "audit_trail":
                kept = records or Storage(
                    name=name,
                    purpose="",
                    keeps_old_versions=None,
                    deletes_after_days=details.period(self.request),
                    read_by_accounts=[],
                )
                self.parts.append(Trail(name=name, purpose=purpose, **self._kept(name, kept)))
            case "encryption_key":
                first = not any(isinstance(part, Key) for part in self.parts)
                self.parts.append(Key(name=name, purpose=purpose, alias=self._alias() if first else None))
            case "role":
                service = trust.in_request(self.request)
                everything = self._reads_everything()
                self.parts.append(Role(name=name, purpose=purpose, reads_everything=everything, service=service))
            case "group":
                self.parts.append(Group(name=name, purpose=purpose, reads_everything=self._reads_everything()))
            case "password_policy":
                self.parts.append(PasswordPolicy(name=ACCOUNT_WIDE, purpose=purpose))
            case "something_else":
                return

    def _connect(self) -> None:
        servers = [part for part in self.parts if isinstance(part, Server)]
        buckets = tuple(part.name for part in self.parts if isinstance(part, Bucket) and not part.receives_access_logs)
        for at, part in enumerate(self.parts):
            if isinstance(part, Server) and buckets:
                self.parts[at] = part.model_copy(update={"stores_in": buckets})
                self.assume(f"{part.name}.stores_in", STORES_FILES)
            if isinstance(part, Database | Folder) and len(servers) > 1:
                self.assume(f"{part.name}.reached_by", EVERY_SERVER)

    def _archive(self) -> None:
        days = details.archived_after(self.request)
        places = [at for at, part in enumerate(self.parts) if isinstance(part, Bucket | Trail)]
        if days is None or len(places) != 1 or not isinstance(bucket := self.parts[places[0]], Bucket):
            return
        if 1 <= days < (bucket.expires_after_days or MOST_DAYS):
            self.parts[places[0]] = bucket.model_copy(update={"archives_after_days": days})

    def _open_key(self) -> None:
        readers = {account for part in self.parts if isinstance(part, Bucket) for account in part.read_by}
        others = dict.fromkeys(re.findall(r"(?<!\d)\d{12}(?!\d)", self.request))
        named = tuple(account for account in others if account not in readers)
        keys = [at for at, part in enumerate(self.parts) if isinstance(part, Key)]
        if keys and named:
            self.parts[keys[0]] = self.parts[keys[0]].model_copy(update={"used_by": named})

    def _reads_everything(self) -> bool:
        return details.reads_everything(self.request) and not any(isinstance(part, Bucket) for part in self.parts)

    def _open_role(self) -> None:
        roles = [at for at, part in enumerate(self.parts) if isinstance(part, Role)]
        named = tuple(dict.fromkeys(re.findall(r"(?<!\d)\d{12}(?!\d)", self.request)))
        if len(roles) == 1 and named and not any(isinstance(part, Key | Bucket) for part in self.parts):
            self.parts[roles[0]] = self.parts[roles[0]].model_copy(update={"used_by": named})

    def _open_server(self) -> None:
        places = [at for at, part in enumerate(self.parts) if isinstance(part, Server)]
        if len(places) != 1 or not isinstance(server := self.parts[places[0]], Server):
            return
        port, everyone = details.port_in(self.request), details.from_anywhere(self.request)
        remote = _word(self.request, REMOTE) or (port is not None and port.number in REMOTE_PORTS)
        if everyone and not remote and not server.open_to_internet:
            field = f"{server.name}.open_to_internet"
            self.assumed = [item for item in self.assumed if item.field != field]
            server = server.model_copy(update={"open_to_internet": True})
        if server.open_to_internet and port and not remote and port.number not in WEB_PORTS:
            server = server.model_copy(update={"port": port})
        self.parts[places[0]] = server

    def complete(self, placed: bool) -> tuple[Required, ...]:
        self._connect()
        self._archive()
        self._open_key()
        self._open_role()
        self._open_server()
        placed = placed or any(isinstance(part, PLACED) for part in self.parts)
        if placed and not any(isinstance(part, Network) for part in self.parts):
            name = self.name("main", "main")
            self.parts.append(self._network(name, "connects the rest of this stack"))
            self.assume(name, NETWORK_ADDED)
        return tuple(sorted(self.parts, key=lambda part: not isinstance(part, Network)))


def _wanted(request: str, things: list[Thing]) -> list[Thing]:
    named = [item for item in things if item.kind != "something_else" and _word(request, BUILT[item.kind])]
    once = {"audit_trail", "password_policy", "network"}
    kept = [item for at, item in enumerate(named) if item.kind not in once or item.kind not in kinds_of(named[:at])]
    return _as_many_as_asked(request, _without_replicas(kept))


def _with_missed_parts(request: str, things: list[Thing]) -> list[Thing]:
    kinds = kinds_of(things)
    missed = [
        (kind, name, purpose or name)
        for kind, name, purpose in details.rights_in(request)
        if kind not in kinds and not (kind == "role" and "server" in kinds)
    ]
    if "audit_trail" not in kinds and details.names_a_trail(request):
        missed.append(("audit_trail", "trail", "records every API call"))
    given = ({"kind": kind, "name": name, "purpose": why, "open_to_internet": False} for kind, name, why in missed)
    return [*things, *map(Thing.model_validate, given)]


def _without_replicas(things: list[Thing]) -> list[Thing]:
    kept = [item for item in things if item.kind != "database" or not details.is_replica(f"{item.name} {item.purpose}")]
    return kept if "database" in kinds_of(kept) else things


def _as_many_as_asked(request: str, things: list[Thing]) -> list[Thing]:
    def copies(item: Thing) -> int:
        alone = sum(other.kind == item.kind for other in things) == 1
        return min(details.how_many(request, item.kind), MOST + 1) if alone else 1

    return [item for item in things for _ in range(copies(item))]


def kinds_of(things: list[Thing]) -> set[str]:
    return {item.kind for item in things}


def _only_mentioned(request: str, things: list[Thing]) -> bool:
    if re.search(MADE, request, re.IGNORECASE):
        return False
    named = len(re.findall(r"\bbuckets?\b", request, re.IGNORECASE))
    return bool({"role", "group"} & kinds_of(things)) and 0 < named == len(re.findall(EXISTING, request, re.IGNORECASE))


def _named_buckets(request: str) -> tuple[str, ...]:
    beside = [name for pattern in BESIDE_BUCKET for name in re.findall(pattern, request.lower())]
    joined = re.findall(r"\b[a-z0-9]+(?:[.-][a-z0-9]+)+\b", request.lower())
    names = dict.fromkeys(name for name in (*beside, *joined) if 3 <= len(name) <= 63)
    return tuple(name for name in names if name not in NOT_A_NAME)[:16]


def _built(request: str, reading: Reading) -> _Stack:
    stack, buckets = _Stack(request), list(reading.buckets)
    things = _with_missed_parts(request, _wanted(request, reading.others))
    if _only_mentioned(request, things):
        buckets = []
    records = None
    if "audit_trail" in kinds_of(things):
        about = [item for item in buckets if _says(f"{item.name} {item.purpose}".replace("_", " "), RECORDS)]
        records = about[0] if about else None
        buckets = [item for item in buckets if item not in about]
    stores = bool(buckets) or bool({"database", "shared_folder", "audit_trail"} & kinds_of(things))
    own_key = _says(request, ENCRYPTED) and stores
    for item in buckets:
        stack.store(item, own_key)
    for item in things:
        if not (own_key and item.kind == "encryption_key"):
            stack.add(item, own_key, records)
    return stack


def _exposure(stack: _Stack, readers: str) -> None:
    buckets = [part for part in stack.parts if isinstance(part, Bucket)]
    if not buckets or any(part.read_by for part in buckets):
        return
    if readers == "not_said":
        stack.assume("exposure", "You did not say who reads the files.")
    if readers == "named_others" and not any(isinstance(part, Role | Group) for part in stack.parts):
        stack.assume(
            "exposure",
            "You named who reads the files. Pulli can let another AWS account in when you give its 12-digit number.",
        )


def _not_understood(needs: tuple[str, ...]) -> Outside:
    listed = " and ".join(filter(None, [", ".join(needs[:-1]), needs[-1]]))
    message = f"This asks for {listed}, and it does not say enough to build that. Say what it is for and who uses it."
    return Outside(needs=needs, message=message)


def _still_out(names: Iterable[str], beyond: Beyond) -> tuple[str, ...]:
    kinds = [item.type.removeprefix("aws_") for item in beyond.extras]
    said = " ".join([*(item.asked for item in (*beyond.extras, *beyond.settings)), *kinds]).replace("_", " ").lower()
    values = " ".join(item.value or "" for item in beyond.settings)

    def met(name: str) -> bool:
        if name in EXTRAS:
            return any(re.match(rf"(?:{EXTRAS[name]})(?:_|$)", kind) for kind in kinds)
        words = [word for word in name.lower().split() if word not in FILLERS]
        return name.split()[-1] in values or all(re.search(rf"\b{re.escape(word)}", said) for word in words)

    return tuple(name for name in dict.fromkeys(names) if not met(name))[:MOST]


def sure(request: str, reading: Reading, beyond: Beyond) -> Beyond:
    things = [item for item in reading.others if item.kind in {"something_else", "database", "server"}]
    needs = set(_still_out(_not_built(request, things), beyond))
    known = {item.type for item in beyond.extras}
    found: list[Extra] = []
    for kind, words in SURE.items():
        name = next((name for name in needs if re.match(rf"aws_(?:{EXTRAS.get(name, '-')})(?:_|$)", kind)), None)
        said = re.search(rf"\b(?:{words})\b", request, re.IGNORECASE)
        again = said and said[0].lower() == "elasticache" and any(item.type == CACHE for item in found)
        if name and said and not again and kind not in known:
            found.append(Extra(type=kind, name="main", asked=said[0]))
    known |= {item.type for item in found}
    for kind, words in NAMED_SERVICES.items():
        said = re.search(rf"\b(?:{USING})({words})\b", request, re.IGNORECASE)
        sentence = re.split(r"[.;!?\n]", request[: said.start()])[-1] if said else ""
        beside = any(other.split("_")[1] == kind.split("_")[1] for other in known)
        if said and not beside and not re.search(ONLY_USED, sentence, re.IGNORECASE):
            found.append(Extra(type=kind, name="main", asked=said[0]))
    known |= {item.type for item in found}
    found += [Extra(type=kind, name="main", asked=said) for kind, said in kinds_said(request) if kind not in known]
    if (named := re.search(ROUTE_53, request, re.IGNORECASE)) and not re.search(NO_ZONE, request, re.IGNORECASE):
        meant = [kind for kind, words in IN_ROUTE_53.items() if re.search(words, request, re.IGNORECASE)]
        found += [Extra(type=kind, name="main", asked=named[0]) for kind in meant if kind not in known]
    return beyond._replace(extras=(*beyond.extras, *found)[:MOST_KINDS])


def with_more(request: str, beyond: Beyond) -> Beyond:
    beyond = with_a_record(beyond)
    kinds = {item.type for item in beyond.extras}
    for (first, second), kind in BELONG.items():
        if first in kinds and kind not in kinds and _word(request, second):
            beyond = beyond._replace(extras=(*beyond.extras, Extra(type=kind, name="main", asked=second.split("|")[0])))
    if kinds >= {FUNCTION, QUEUE} and FED not in kinds and (said := re.search(FEEDS, request, re.IGNORECASE)):
        beyond = beyond._replace(extras=(*beyond.extras, Extra(type=FED, name="main", asked=said[0][:200])))
    if said := needs_a_schedule(request, {item.type for item in beyond.extras}):
        return beyond._replace(extras=(*beyond.extras, Extra(type=SCHEDULE, name="schedule", asked=said)))
    return beyond


def with_free_names(library: Library, homes: Sequence[str], plan: Iterable[str], beyond: Beyond) -> Beyond:
    taken = {address for address in plan if address.split(".")[0] in COMPANIONS and address not in homes}
    names: dict[str, str] = {}
    extras: list[Extra] = []
    for extra in beyond.extras:
        blocks = hcl.blocks(library.examples.of(extra.type, extra.name))
        mine = {block.labels[0] for block in blocks if block.labels[1:] == (extra.name,)} & COMPANIONS
        name = extra.name
        if extra.type not in COMPANIONS and any(f"{kind}.{name}" in taken for kind in mine):
            name = f"{name[:28]}_{extra.type.split('_')[-1][:11]}"
            names[extra.address] = f"{extra.type}.{name}"
        taken |= {f"{kind}.{name}" for kind in mine}
        extras.append(extra.model_copy(update={"name": name}))
    settings = [item.model_copy(update={"address": names.get(item.address, item.address)}) for item in beyond.settings]
    return beyond._replace(extras=tuple(extras), settings=tuple(settings))


def with_a_record(beyond: Beyond) -> Beyond:
    kinds = {item.type for item in beyond.extras}
    if ZONE not in kinds or RECORD in kinds or not kinds & REACHED_BY.keys():
        return beyond
    return beyond._replace(extras=(*beyond.extras, Extra(type=RECORD, name="main", asked="Route 53")))


def interpret(
    request: str, reading: Reading, default_region: str, beyond: Beyond = NOTHING_BEYOND
) -> IntentRead | IntentAsked | IntentOutside:
    needs = _not_built(request, reading.others)
    others = [item for item in reading.others if not _beyond(request, item)]
    stack = _built(request, reading.model_copy(update={"others": others}))
    resources = stack.complete(beyond.placed)
    if not resources and not beyond.extras:
        return IntentOutside(outside=_not_understood(needs) if needs else NOTHING)
    if len(resources) > MOST:
        return IntentOutside(outside=TOO_MANY)
    _exposure(stack, reading.readers)
    region = region_in(request)
    first: list[Assumption] = []
    if region is None:
        first.append(Assumption(field="region", because="You did not name a region."))
    confidential = reading.sensitivity == "confidential" or _says(request, PRIVATE_MATTERS)
    if not _says(request, "confidential|sensitive") and any(isinstance(part, STORES) for part in resources):
        because = CONFIDENTIAL_BECAUSE if confidential else INTERNAL_BECAUSE
        first.append(Assumption(field="sensitivity", because=because))
    intent = IntentSpec(
        title=_slug(reading.stack_name, "-", 40) or "stack",
        resources=resources,
        sensitivity=Sensitivity.CONFIDENTIAL if confidential else Sensitivity.INTERNAL,
        region=region or default_region,
        assumptions=(*first, *stack.assumed),
        left_out=_still_out(_left_out(request, reading.others, resources, needs), beyond),
        extras=beyond.extras,
        settings=beyond.settings,
        named_buckets=_named_buckets(request),
    )
    kept_private = _says(request, KEPT_PRIVATE)
    if reading.readers == "everyone" and not kept_private and any(isinstance(part, Bucket) for part in resources):
        return IntentAsked(question=EXPOSURE, draft=intent)
    return IntentRead(intent=intent)


def answered(draft: IntentSpec, choice: str) -> IntentRead | IntentOutside:
    return IntentRead(intent=draft) if choice == "private" else IntentOutside(outside=PUBLIC)


OF_THINGS = {
    "server": "aws_instance",
    "database": "aws_db_instance",
    "network": "aws_vpc",
    "shared_folder": "aws_efs_file_system",
    "audit_trail": "aws_cloudtrail",
    "encryption_key": "aws_kms_key",
    "role": "aws_iam_role",
    "group": "aws_iam_group",
}
BUCKET, NETWORK = "aws_s3_bucket", "aws_vpc"


def _another(said: naming.Said) -> dict[str, str]:
    return {"name": said.name, "purpose": said.name}


def with_their_names(request: str, reading: Reading) -> Reading:
    said = naming.names_said(request)
    kinds = [OF_THINGS[item.kind] for item in reading.others if item.kind in OF_THINGS]
    every = {*kinds, *([BUCKET] if reading.buckets else [])}
    named = {kind: naming.names_of(said, kind, every) for kind in every}
    stores = naming.in_their_place([item.name for item in reading.buckets], named.get(BUCKET, []))
    places = {kind: [at for at, it in enumerate(reading.others) if OF_THINGS.get(it.kind) == kind] for kind in kinds}
    others = list(reading.others)
    for kind, found in places.items():
        names = naming.in_their_place([others[at].name for at in found], named[kind])
        for at, name in zip(found, names, strict=True):
            others[at] = others[at].model_copy(update={"name": name})
        if kind != NETWORK:
            others += [others[found[0]].model_copy(update=_another(it)) for it in naming.not_there(names, named[kind])]
    buckets = [item.model_copy(update={"name": name}) for item, name in zip(reading.buckets, stores, strict=True)]
    buckets += [buckets[0].model_copy(update=_another(it)) for it in naming.not_there(stores, named.get(BUCKET, []))]
    if len(buckets) == 1 and re.search(ANOTHER_BUCKET, request, re.IGNORECASE):
        sent = "the logs of the first one" if _says(request, ACCESS_LOGS) else "what the first one sends"
        buckets.append(buckets[0].model_copy(update={"name": "second", "purpose": f"keeps {sent}"}))
    return reading.model_copy(update={"buckets": buckets, "others": others})


async def understand(
    model: Model, library: Library, request: str, default_region: str
) -> IntentRead | IntentAsked | IntentOutside:
    given = prompt("understand", f"<request>\n{quoted(request)}\n</request>", Reading.model_json_schema())
    finished, use = await ask(model, given)
    try:
        reading = Reading.model_validate_json(finished.text)
    except ValidationError as error:
        raise ModelUnavailable("The model did not return a readable answer") from error
    if re.search(SENDS_FILES, request, re.IGNORECASE):
        others = [
            item
            for item in reading.others
            if item.kind != "server" or not _says(f"{item.name} {item.purpose}".replace("_", " "), "s?ftps?")
        ]
        reading = reading.model_copy(update={"others": others})
    if keeps_a_secret(request):
        others = [item for item in reading.others if item.kind != "password_policy"]
        reading = reading.model_copy(update={"others": others})
    reading = with_their_names(request, reading)
    found = interpret(request, reading, default_region)
    if isinstance(found, IntentOutside) and found.outside == TOO_MANY:
        return found.model_copy(update={"use": use})
    draft = found.intent if isinstance(found, IntentRead) else found.draft if isinstance(found, IntentAsked) else None
    likely = [kind for name in (draft.left_out if draft else ()) for kind in LIKELY.get(name, ())]
    beyond, more = await notice(model, library, request, draft, likely)
    parts, plan = draft.resources if draft else (), planned(library, draft)
    beyond = with_exact_names(library.provider, request, parts, sure(request, reading, beyond), plan)
    if beyond.extras or beyond.settings:
        beyond = with_free_names(library, [part.address for part in parts], plan, with_more(request, beyond))
        kinds = [*(part.address.split(".")[0] for part in parts), *(item.type for item in beyond.extras)]
        needed = library.examples.need_a_network(item.type for item in beyond.extras)
        beyond = beyond._replace(placed=needed or bool(goes_inside(request, kinds)))
        own = [item for item in beyond.extras if item.type == NETWORK]
        if beyond.placed and own and not any(isinstance(part, Network) for part in parts):
            beyond = beyond._replace(extras=tuple(item for item in beyond.extras if item is not own[0]))
        found = interpret(request, reading, default_region, beyond)
    return found.model_copy(update={"use": total([use, *more])})
