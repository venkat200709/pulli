import re
from typing import Literal

from pydantic import BaseModel, ValidationError

from pulli.events import IntentAsked, IntentOutside, IntentRead
from pulli.intent import Assumption, Choice, IntentSpec, Outside, Question, Required, Sensitivity
from pulli.models.base import Model, ModelUnavailable
from pulli.prompting import ask, prompt, quoted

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
OTHER_SERVICES = {
    "a database": "postgres(?:ql)?|mysql|mariadb|aurora|rds|dynamodb|database",
    "a server": "ec2|servers?|virtual machines?|vms?|containers?|ecs|eks|kubernetes",
    "a network": "vpc|subnets?|load balancers?|vpn|network",
    "a function": "lambda|functions?",
    "a queue": "sqs|sns|queues?|kafka|kinesis",
    "a website": "website|site|cloudfront|cdn",
    "an audit trail": "cloudtrail|audit trail|api calls?",
}
VERSIONS = r"version|history|undo|previous|restor|recover|roll ?back|overwrit"
KEPT = r"(?:never|nothing|not|don't|no)\b[^.,;]*\b(?:delet|expir|remov)|forever\b|indefinitely\b|permanently\b"
PRIVATE_MATTERS = (
    "invoices?|payments?|payroll|salar(?:y|ies)|tax|bank|financ|medical|patients?|health|passports?|identity|"
    "personal|legal|contracts?|confidential|sensitive"
)
PERIOD = r"\b(?:day|week|month|year)s?\b"
CONFIDENTIAL_BECAUSE = "The files sound like personal or business records."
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
    needs=("a website",),
    message=(
        "Files that anyone can read need a content delivery network in front of a private bucket. "
        "Pulli builds only S3 storage so far. Ask for private storage to continue."
    ),
)
NOTHING = Outside(needs=(), message="This does not say what to store. Describe the files and who uses them.")


class Bucket(BaseModel):
    name: str
    purpose: str
    keeps_old_versions: bool | None
    deletes_after_days: int | None


class Reading(BaseModel):
    stack_name: str
    buckets: list[Bucket]
    readers: Literal["everyone", "only_us", "not_said"]
    sensitivity: Literal["internal", "confidential"]
    other_services: list[str]


def _slug(text: str, joiner: str, limit: int) -> str:
    words = re.sub(r"[^a-z0-9]+", joiner, text.lower()).strip(joiner)
    return re.sub(r"^[0-9_-]+", "", words)[:limit].strip(joiner)


def _says(request: str, pattern: str) -> bool:
    return re.search(rf"\b(?:{pattern})", request, re.IGNORECASE) is not None


def region_in(request: str) -> str | None:
    if code := re.search(r"\b(?:us|eu|ap|sa|ca|me|af|il|mx)-[a-z]+(?:-[a-z]+)?-\d\b", request.lower()):
        return code[0]
    return next((code for code, names in PLACES.items() if _says(request, rf"(?:{names})\b")), None)


def _other_services(request: str, claimed: list[str]) -> tuple[str, ...]:
    said = " ".join(claimed).lower().replace("_", " ")
    mentioned = [name for name, words in OTHER_SERVICES.items() if _says(request, rf"(?:{words})\b")]
    known = mentioned if any(_says(said, OTHER_SERVICES[name]) for name in mentioned) else []
    unknown = [
        item.lower()
        for item in claimed
        if not any(_says(item, words) for words in OTHER_SERVICES.values())
        and any(len(word) > 3 and word in request.lower() for word in item.lower().split())
        and not _says(item, "s3|storage|bucket|file|encrypt|kms|key|access|polic|version|log")
    ]
    return tuple(dict.fromkeys([*known, *unknown]))


def _resources(request: str, buckets: list[Bucket]) -> tuple[tuple[Required, ...], list[Assumption]]:
    found: dict[str, Required] = {}
    assumed: list[Assumption] = []
    for bucket in buckets[:5]:
        name = _slug(bucket.name, "_", 40) or "files"
        if name in found:
            name = f"{name[:37]}_{len(found) + 1}"
        versions = bool(bucket.keeps_old_versions) and _says(request, VERSIONS)
        days = bucket.deletes_after_days if re.search(PERIOD, request, re.IGNORECASE) else None
        days = days if days and 1 <= days <= 36500 else None
        found[name] = Required(
            name=name, purpose=bucket.purpose.strip()[:120] or name, keeps_versions=versions, expires_after_days=days
        )
        if not versions:
            assumed.append(Assumption(field=f"{name}.keeps_versions", because="You did not ask for old versions."))
        if days is None and not _says(request, KEPT):
            assumed.append(
                Assumption(field=f"{name}.expires_after_days", because="You did not say how long to keep files.")
            )
    return tuple(found.values()), assumed


def interpret(request: str, reading: Reading, default_region: str) -> IntentRead | IntentAsked | IntentOutside:
    needs = _other_services(request, reading.other_services)
    if needs:
        listed = " and ".join(filter(None, [", ".join(needs[:-1]), needs[-1]]))
        message = (
            f"This also needs {listed}. Pulli builds only S3 storage so far. Ask for the storage alone to continue."
        )
        return IntentOutside(outside=Outside(needs=needs, message=message))
    if not reading.buckets:
        return IntentOutside(outside=NOTHING)
    resources, assumed = _resources(request, reading.buckets)
    region = region_in(request)
    if region is None:
        assumed.insert(0, Assumption(field="region", because="You did not name a region."))
    confidential = reading.sensitivity == "confidential" or _says(request, PRIVATE_MATTERS)
    if not _says(request, "confidential|sensitive"):
        because = CONFIDENTIAL_BECAUSE if confidential else INTERNAL_BECAUSE
        assumed.insert(1 if region is None else 0, Assumption(field="sensitivity", because=because))
    if reading.readers == "not_said":
        assumed.append(Assumption(field="exposure", because="You did not say who reads the files."))
    intent = IntentSpec(
        title=_slug(reading.stack_name, "-", 40) or "storage",
        resources=resources,
        sensitivity=Sensitivity.CONFIDENTIAL if confidential else Sensitivity.INTERNAL,
        region=region or default_region,
        assumptions=tuple(assumed),
    )
    if reading.readers == "everyone":
        return IntentAsked(question=EXPOSURE, draft=intent)
    return IntentRead(intent=intent)


def answered(draft: IntentSpec, choice: str) -> IntentRead | IntentOutside:
    return IntentRead(intent=draft) if choice == "private" else IntentOutside(outside=PUBLIC)


async def understand(model: Model, request: str, default_region: str) -> IntentRead | IntentAsked | IntentOutside:
    given = prompt("understand", f"<request>\n{quoted(request)}\n</request>", Reading.model_json_schema())
    finished, use = await ask(model, given)
    try:
        reading = Reading.model_validate_json(finished.text)
    except ValidationError as error:
        raise ModelUnavailable("The model did not return a readable answer") from error
    return interpret(request, reading, default_region).model_copy(update={"use": use})
