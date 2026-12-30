import re

from pulli.live.stacks import Facts
from pulli.shapes import Frozen

SERVICES: dict[str, tuple[str, tuple[str, ...]]] = {
    "Amazon S3": (r"(?:Amazon (?:S3|Simple Storage Service))", ("aws_s3_bucket",)),
    "Amazon RDS": (r"(?:(?:Amazon )?RDS|Amazon Relational Database Service)", ("aws_db_instance",)),
    "Amazon EC2": (r"(?:Amazon (?:EC2|Elastic Compute Cloud))", ("aws_instance",)),
    "Amazon EBS": (r"(?:Amazon (?:EBS|Elastic Block Store))", ("aws_ebs_volume", "aws_instance")),
    "Amazon EFS": (r"(?:Amazon (?:EFS|Elastic File System))", ("aws_efs_file_system",)),
    "Amazon VPC": (r"(?:Amazon (?:VPC|Virtual Private Cloud))", ("aws_vpc",)),
    "AWS KMS": (r"(?:AWS (?:KMS|Key Management Service))", ("aws_kms_key",)),
    "AWS IAM": (
        r"(?:(?:AWS )?IAM|AWS Identity and Access Management)(?! Identity Center)",
        ("aws_iam_role", "aws_iam_group", "aws_iam_policy", "aws_iam_user", "aws_iam_account_password_policy"),
    ),
    "AWS CloudTrail": (r"(?:AWS CloudTrail)", ("aws_cloudtrail",)),
    "Amazon CloudWatch Logs": (r"(?:Amazon CloudWatch Logs)", ("aws_cloudwatch_log_group",)),
}
SOMETHING_ELSE = (
    r"(?!(?:[\s-]+[\w.]+){0,3}[\s-]+(?:client|driver|sdk|cli|connector|library|plugin|plug-in|agent|utils|utilities"
    r"|builder|toolkit|tool|console|wrapper|operator|provider|authenticator|exporter|hibernation|connect|action"
    r"|module|extension)s?\b)"
)
BEFORE = r"(?<!Mountpoint for )(?<!\w)"
ENGINES = {
    "postgres": r"Postgre(?:s|SQL)",
    "mysql": r"MySQL",
    "mariadb": r"MariaDB",
    "oracle": r"Oracle",
    "sqlserver": r"SQL Server",
    "db2": r"Db2",
}


class About(Frozen):
    services: tuple[str, ...] = ()
    kinds: tuple[str, ...] = ()
    engines: tuple[str, ...] = ()
    tool: str | None = None
    version: str | None = None
    benchmark: str | None = None
    numbers: tuple[str, ...] = ()
    repository: str | None = None
    folders: tuple[str, ...] = ()


def bulletin(title: str) -> About:
    named = {
        name: kinds
        for name, (words, kinds) in SERVICES.items()
        if re.search(BEFORE + words + r"(?!\w)" + SOMETHING_ELSE, title, re.IGNORECASE)
    }
    engines = [name for name, words in ENGINES.items() if re.search(rf"\b{words}\b", title, re.IGNORECASE)]
    return About(
        services=tuple(named),
        kinds=tuple(dict.fromkeys(kind for kinds in named.values() for kind in kinds)),
        engines=tuple(engines) if "Amazon RDS" in named else (),
    )


def newer(version: str, than: str) -> bool:
    def parts(text: str) -> tuple[int, ...]:
        return tuple(int(part) for part in re.findall(r"\d+", text))

    return parts(version) > parts(than)


def _listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


class Subject(Frozen):
    facts: Facts
    tools: dict[str, str]
    benchmark: str
    numbers: tuple[str, ...]
    repository: str | None = None
    folder: str | None = None


def _version(about: About, stack: Subject) -> str | None:
    used = stack.tools.get(about.tool or "")
    if not used or not about.version or not newer(about.version, used):
        return None
    if about.tool == "checkov":
        return f"It was last checked with Checkov {used}"
    shared = [kind for kind in about.kinds if kind in stack.facts.kinds]
    return f"The notes name {_listed(shared)}" if shared else None


def _folder(about: About, stack: Subject) -> str | None:
    same = (stack.repository or "").lower() == (about.repository or "").lower()
    if not same or stack.folder not in about.folders:
        return None
    return "It comes from this repository" if stack.folder == "." else f"It comes from the folder {stack.folder}"


def why(about: About, stack: Subject) -> str | None:
    if about.repository:
        return _folder(about, stack)
    if about.tool:
        return _version(about, stack)
    if about.benchmark:
        shared = [number for number in about.numbers if number in stack.numbers]
        return f"It has a check for {_listed(shared)}" if shared and about.benchmark == stack.benchmark else None
    services = [name for name in about.services if set(SERVICES[name][1]) & set(stack.facts.kinds)]
    if "Amazon RDS" in services and about.engines and stack.facts.engines:
        services = [name for name in services if name != "Amazon RDS" or set(about.engines) & set(stack.facts.engines)]
    return f"It uses {_listed(services)}" if services else None
