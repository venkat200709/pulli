import re
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

from pydantic import BaseModel, Field, ValidationError

from pulli import hcl
from pulli.events import ModelUse
from pulli.intent import AskedSetting, Extra, Group, IntentSpec, Required, Role
from pulli.library import Library
from pulli.models.base import Model, ModelUnavailable
from pulli.prompting import ask, prompt, quoted
from pulli.provider import OFTEN_LEFT_OUT, Provider, distinctive, heard, said_in, unsaid
from pulli.screen import refused_kind

STRONG, MOST_KINDS, MOST_SETTINGS, MOST_NAMED = 0.8, 12, 24, 10
NAMES = ("name", "bucket", "identifier", "description", "tags")
NAMED = r"\b(?:named?|names|called|tag(?:s|ged)?|titled|labell?ed)\b"
QUOTED = r"[\"“”`]([^\"“”`\n]{1,80})[\"“”`]|(?<!\w)'([^'\n]{1,80})'(?!\w)"
SIZES = r"\b(?:db\.|cache\.)?[a-z]\d[a-z]{0,3}\.(?:nano|micro|small|medium|\d*x?large)\b|\b(?:io[12]|gp[23]|st1|sc1)\b"
AMOUNTS = r"\b(\d{1,6})\s?(?:gb|gib|tb|mb|iops|minutes?|hours?|days?|seconds?|vcpus?)\b"
FOUR = r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?(?![\d.])"
NEVER = {"aws_connect_instance", "aws_default_subnet", "aws_default_vpc", "aws_internet_gateway_attachment"}
ELSEWHERE = {"provider", "password", "user_data", "user_data_base64", "password_wo", "secret_string"}
ACTED_ON = r"\b(?:may|can|could|able to|allowed to|reads?|writes?)\b"
ENGINES = r"\b(?:mysql|mariadb|postgres\w*|sql|rds|database)\b"
ONCE = {"aws_iam_group_membership", "aws_iam_account_password_policy"}
OF_A_BUCKET, OFTEN_MISTAKEN = "aws_s3_bucket_", {"aws_s3_bucket_logging"}
ONLY_THERE = {
    "bucket_namespace",
    "custom_iam_instance_profile",
    "replica_mode",
    "replicate_source_db",
    "replicate_source_db_cluster",
}
CODE = r"jsonencode|\$\{|^\s*\{\s*\"|\b(?:aws|data|var|local|module)[_.]\w+\.\w+"
A_NUMBER = r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|twelve|a|an|half)\b"
CLUSTERED = r"cluster|aurora|elasti|redis"
ENOUGH_WORDS = 0.7
MAKING = "create|set up|provision|deploy|build|configure|generate|make|launch|add|define|establish|want|need"
MADE = r"creates|creating|establishes|provisions|deploys|configures|defines|sets up|adds"
FIRST_WORDS = r"^\s*\w+\s+(?:an?|the)\s+"
AND_ALSO = r"(?:and|with|plus)\s+(?:an?|another)\s+"
STATED = rf"{FIRST_WORDS}|\b(?:(?:{MAKING}|{MADE})\s+(?:me\s+|us\s+)?(?:an?\s+|the\s+|new\s+)*|{AND_ALSO})"
JOINING = {
    *("and", "or", "so", "than", "that", "then", "the", "to", "using", "where", "which", "with", "without"),
    *("as", "at", "behind", "by", "for", "from", "in", "inside", "into", "of", "on", "over", "running"),
    *("called", "logging", "named"),
}
SERVICE_WORDS = {
    "db": ("db", "database", "rds"),
    "dynamodb": ("dynamodb", "table"),
    "iam": ("iam",),
    "lb": ("load balancer", "alb", "nlb"),
    "s3": ("s3", "bucket"),
}
ALLOWED = r"\b(?:may|can|could|able to|allowed to|lets?|permission to|rights? to)\b"
CALLED = r"\s+(?:named|called)\s+[\"“'`]?([\w-]+)"
_CALLED = {
    "aws_cloudtrail": "cloudtrail",
    "aws_db_instance": "rds",
    "aws_instance": "ec2",
    "aws_s3_bucket": "s3",
}
YES, NO = {"true", "yes", "on", "enabled", "enable"}, {"false", "no", "off", "disabled", "disable"}


def _text(most: int) -> Any:
    return Field(json_schema_extra={"maxLength": most})


class Missing(BaseModel):
    type: str
    name: str = _text(40)
    words: str = _text(160)


class Value(BaseModel):
    setting: str
    value: str = _text(160)
    words: str = _text(160)


class Rest(BaseModel):
    resources: list[Missing] = []
    settings: list[Value] = []


class Beyond(NamedTuple):
    extras: tuple[Extra, ...] = ()
    settings: tuple[AskedSetting, ...] = ()
    placed: bool = False


def values_in(request: str) -> list[str]:
    found = [one or other for one, other in re.findall(QUOTED, request)]
    found += re.findall(FOUR, request) + re.findall(SIZES, request, re.IGNORECASE)
    found += re.findall(AMOUNTS, request, re.IGNORECASE)
    return list(dict.fromkeys(item.strip() for item in found if item.strip()))


def _has(text: str, value: str) -> bool:
    return re.search(rf"(?<![\w.]){re.escape(value)}(?![\w.]\w)", text, re.IGNORECASE) is not None


def planned(library: Library, intent: IntentSpec | None) -> dict[str, hcl.Block]:
    if intent is None:
        return {}
    return {block.address: block for block in hcl.blocks(library.patterns.stack(intent)) if block.kind == "resource"}


class Noticing:
    def __init__(
        self,
        provider: Provider,
        request: str,
        plan: Mapping[str, hcl.Block],
        parts: tuple[Required, ...] = (),
        likely: Iterable[str] = (),
    ) -> None:
        self.provider, self.request, self.plan, self.parts = provider, request, plan, parts
        self.likely = tuple(likely)
        self.kinds = {address.split(".")[0] for address in plan}
        strong = {name for name in provider.named_in(request, STRONG) if self.may(name)}
        strong |= {name for name in provider.kinds if name.startswith(OF_A_BUCKET) and self._named(name)}
        self.missing = {name for name in strong - self.kinds if not self.has_longer(name, request)}
        self.types = self._types()
        self.homes = self._homes(strong)
        self.settings = self._settings()

    def may(self, kind: str) -> bool:
        return kind not in NEVER and refused_kind(kind) is None

    def _named(self, kind: str) -> bool:
        return kind not in OFTEN_MISTAKEN and not unsaid(kind, self.request) - OFTEN_LEFT_OUT

    def has_longer(self, kind: str, words: str) -> bool:
        said = said_in(re.sub(ENGINES, "db", words, flags=re.IGNORECASE))
        mine = set(distinctive(kind))
        longer = [set(distinctive(name)) for name in self.kinds if not name.startswith("aws_default_")]
        return any(mine < other and (other - mine) & said for other in longer)

    def _types(self) -> list[str]:
        found = [name for name in self.provider.named_in(self.request) if name not in self.kinds and self.may(name)]
        return list(dict.fromkeys([*self.likely, *found]))[:MOST_KINDS]

    def _homes(self, strong: set[str]) -> list[str]:
        main = [part.address for part in self.parts]
        return list(dict.fromkeys([*main, *(name for name in self.plan if name.split(".")[0] in strong)]))

    def _settings(self) -> dict[str, str]:
        named = re.search(NAMED, self.request, re.IGNORECASE) is not None or bool(values_in(self.request))
        ranked: list[tuple[int, str, str]] = []
        for home in self.homes:
            kind = home.split(".")[0]
            shape = self.provider.top(kind)
            said = [name for name in self.provider.settings_in(kind, self.request) if name in shape]
            names = [name for name in NAMES if named and name in shape]
            for at, name in enumerate(dict.fromkeys([*names, *said])):
                if name not in ELSEWHERE and not name.endswith("_prefix"):
                    ranked.append((at, f"{home}.{name}", shape[name]))
        return {name: kind for _, name, kind in sorted(ranked, key=lambda item: item[0])[:MOST_SETTINGS]}

    def now(self, name: str) -> str | None:
        home, setting = name.rsplit(".", 1)
        text = self.plan[home].text if home in self.plan else ""
        place = hcl.settings(text).get(setting)
        if place is None:
            return None
        return " ".join(text[place[0] : place[1]].split())[:80]

    @property
    def worth_asking(self) -> bool:
        text = "\n".join(block.text for block in self.plan.values())
        if self.likely or self.missing or any(not _has(text, value) for value in values_in(self.request)):
            return True
        strong = {
            f"{home}.{name}"
            for home in self.homes
            for name in self.provider.settings_in(home.split(".")[0], self.request, STRONG)
            if name not in NAMES and not set(distinctive(name)) <= set(distinctive(home.split(".")[0]))
        }
        if any(self.now(name) is None for name in strong & self.settings.keys()):
            return True
        said = set(re.findall(r"[a-z0-9]+", self.request.lower())) & self.provider.services
        have = {kind.split("_")[1] for kind in self.kinds} | {_CALLED[kind] for kind in self.kinds if kind in _CALLED}
        return bool(said - have)

    def question(self) -> str:
        have = "\n".join(f"- {address}" for address in self.plan) or "- nothing yet"
        settings = "\n".join(
            f"- {name} ({kind}), {f'now {now}' if (now := self.now(name)) else 'not set'}"
            for name, kind in self.settings.items()
        )
        return "\n\n".join(
            [
                f"<request>\n{quoted(self.request)}\n</request>",
                f"The plan has:\n{have}",
                *(["Types to choose from:\n" + "\n".join(f"- {name}" for name in self.types)] if self.types else []),
                *([f"Settings to choose from:\n{settings}"] if settings else []),
            ]
        )

    def form(self) -> dict[str, Any]:
        shape = Rest.model_json_schema()
        choices = (("resources", "Missing", "type", self.types), ("settings", "Value", "setting", list(self.settings)))
        for part, name, field, known in choices:
            if known:
                shape["$defs"][name]["properties"][field]["enum"] = known
                shape["properties"][part] = {**shape["properties"][part], "maxItems": MOST_NAMED}
                del shape["properties"][part]["default"]
            else:
                del shape["properties"][part], shape["$defs"][name]
        shape["required"] = list(shape["properties"])
        return shape


def _asked(request: str, words: str) -> bool:
    said, wanted = said_in(request), said_in(words)
    return bool(wanted) and sum(heard(word, said) > 0 for word in wanted) >= ENOUGH_WORDS * len(wanted)


def _listed(value: str) -> list[str]:
    return [item.strip(" \"'") for item in re.split(r"[,;]|\band\b", value.strip("[] ")) if item.strip(" \"'")]


def written(kind: str, value: str) -> str | None:
    value = value.strip().strip("\"'").strip()
    if not value:
        return None
    match kind.split(" ")[0]:
        case "string":
            return hcl.quoted(value)
        case "bool":
            return "true" if value.lower() in YES else "false" if value.lower() in NO else None
        case "number":
            found = re.fullmatch(r"(\d{1,9})(?:\s?[a-z]+)?", value, re.IGNORECASE)
            return found[1] if found else None
        case "list" | "set" if kind.endswith("of string"):
            return f"[{', '.join(map(hcl.quoted, _listed(value)))}]"
        case "map":
            pairs = [re.split(r"\s*[=:]\s*", item, maxsplit=1) for item in _listed(value.strip("{} "))]
            whole = [pair if len(pair) == 2 else ["Name", *pair] for pair in pairs]
            named = [[text.strip(" \"'") for text in pair] for pair in whole]
            if any("=" in text for _, text in named):
                return None
            return (
                f"{{ {', '.join(f'{hcl.quoted(key)} = {hcl.quoted(text)}' for key, text in named)} }}"
                if named
                else None
            )
        case _:
            return None


def _slug(text: str) -> str:
    return re.sub(r"^[0-9_]+", "", re.sub(r"[^a-z0-9]+", "_", text.lower()))[:40].strip("_")


def _free(name: str, kind: str, taken: Iterable[str]) -> str:
    known = set(taken)
    names = (name, *(f"{name[:37]}_{number}" for number in range(2, 20)))
    return next(item for item in names if f"{kind}.{item}" not in known)


def _about(words: str, setting: str, value: str) -> bool:
    if value.strip().lower() not in YES | NO and _has(words, value.strip().strip("\"'")):
        return True
    return bool(set(distinctive(setting)) & said_in(words))


def _squeezed(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _acted_on(seen: Noticing, words: str) -> bool:
    before = ""
    if any(isinstance(part, Role | Group) for part in seen.parts):
        before = re.split(r"[.;!?\n]", seen.request.lower().partition(words.lower())[0])[-1]
    return re.search(ACTED_ON, f"{before} {words}", re.IGNORECASE) is not None


def _meant(seen: Noticing, kind: str, words: str) -> bool:
    if kind in seen.likely:
        return True
    if unsaid(kind, seen.request) - OFTEN_LEFT_OUT or _acted_on(seen, words):
        return False
    if "_cluster" in kind and "aws_db_instance" in seen.kinds and not re.search(CLUSTERED, seen.request, re.IGNORECASE):
        return False
    return unsaid(kind, words) != set(distinctive(kind)) and not seen.has_longer(kind, words)


def _worth_setting(seen: Noticing, setting: str, kind: str, value: str) -> bool:
    if setting in ONLY_THERE or re.search(CODE, value):
        return False
    if kind == "number":
        return _has(seen.request, value.split(" ")[0]) or re.search(A_NUMBER, seen.request, re.IGNORECASE) is not None
    if kind != "string" or _squeezed(value) in _squeezed(seen.request):
        return True
    return setting not in NAMES and setting.endswith(("_identifier", "_id"))


def _already(item: Missing, other: Extra) -> bool:
    mine, theirs = set(distinctive(item.type)), set(distinctive(other.type))
    return mine <= theirs <= said_in(item.words) or item.type == other.type


def _extras(seen: Noticing, found: Iterable[Missing]) -> tuple[Extra, ...]:
    extras: dict[str, Extra] = {}
    for item in found:
        if item.type not in seen.types or not _asked(seen.request, item.words):
            continue
        if not _meant(seen, item.type, item.words):
            continue
        name = _free(_slug(item.name) or "main", item.type, [*seen.plan, *extras])
        twice = (other for other in extras.values() if other.type == item.type)
        if not any(item.type in ONCE or other.asked == item.words[:200] for other in twice):
            extra = Extra(type=item.type, name=name, asked=item.words[:200])
            extras[extra.address] = extra
    for item in (*stated(seen), *by_their_last_words(seen)):
        name = _free(_slug(item.name) or "main", item.type, [*seen.plan, *extras])
        if not any(_already(item, other) for other in extras.values()):
            extras[f"{item.type}.{name}"] = Extra(type=item.type, name=name, asked=item.words[:200])
    return tuple(_as_it_is_called(seen, item) for item in extras.values())[:MOST_KINDS]


def _as_it_is_called(seen: Noticing, extra: Extra) -> Extra:
    if extra.type == "aws_instance" and re.search(r"\binstance profiles?$", extra.asked, re.IGNORECASE):
        return extra.model_copy(update={"type": "aws_iam_instance_profile"})
    found = re.fullmatch(r"aws_(\w+?)_parameter_group", extra.type)
    kind = f"aws_{found[1]}_cluster_parameter_group" if found else ""
    if kind not in seen.provider.kinds or re.search(r"\binstances?\b", seen.request, re.IGNORECASE):
        return extra
    return extra.model_copy(update={"type": kind}) if re.search(r"\bcluster\b", seen.request, re.IGNORECASE) else extra


def _phrase(text: str) -> list[str]:
    words: list[str] = []
    for word in re.split(r"\s+", re.split(r"[.,;:!?()\n\"“]", text, maxsplit=1)[0]):
        if not word or word.lower() in JOINING:
            break
        words.append(word)
    return words[:8]


def stated(seen: Noticing) -> Iterable[Missing]:
    for intro in re.finditer(STATED, seen.request, re.IGNORECASE):
        before = re.split(r"[.;!?\n]", seen.request[: intro.start()])[-1]
        words = _phrase(seen.request[intro.end() :])
        spans = [(start, end) for end in range(len(words), 0, -1) for start in range(end - 1)]
        for start, end in spans:
            said = " ".join(words[start:end])
            kind = f"aws_{re.sub(r'[^a-z0-9]+', '_', said.lower())}"
            kind = kind if kind in seen.provider.kinds else kind.removesuffix("s")
            if kind in seen.provider.kinds and kind not in seen.kinds and seen.may(kind):
                if not re.search(ALLOWED, before, re.IGNORECASE):
                    after = seen.request[intro.end() :].partition(said)[2]
                    name = re.match(CALLED, after, re.IGNORECASE)
                    yield Missing(type=kind, name=name[1] if name else said, words=" ".join(words))
                break


def by_their_last_words(seen: Noticing) -> Iterable[Missing]:
    said = f" {' '.join(re.findall(r'[a-z0-9]+', seen.request.lower()))} "
    taken: list[str] = []
    for kind in sorted(seen.provider.kinds, key=len, reverse=True):
        service, *rest = kind.removeprefix("aws_").removeprefix("vpc_").split("_")
        words = " ".join(rest)
        if len(rest) < 2 or service == "default" or re.search(r"^aws_iam_.*policy", kind):
            continue
        if kind in seen.kinds or not seen.may(kind) or f" {words} " not in said:
            continue
        if any(f" {words} " in f" {other} " for other in taken) or not _says_service(service, said):
            continue
        sentence = next((it for it in re.split(r"[.;!?\n]", said) if words in it), said)
        before = sentence.partition(words)[0]
        if re.search(ALLOWED, before) or re.search(r"\bfor (?:\w+ ){0,3}$", before):
            continue
        taken.append(words)
        yield Missing(type=kind, name=words, words=words)


def _says_service(service: str, said: str) -> bool:
    return any(f" {word} " in said for word in SERVICE_WORDS.get(service, (service,)))


def _settings(seen: Noticing, found: Iterable[Value]) -> tuple[AskedSetting, ...]:
    settings: dict[str, AskedSetting] = {}
    for item in found:
        kind = seen.settings.get(item.setting)
        if kind is None or not _asked(seen.request, item.words):
            continue
        address, name = item.setting.rsplit(".", 1)
        if not _about(item.words, name, item.value) or not _worth_setting(seen, name, kind, item.value):
            continue
        if name not in NAMES and name.endswith(("_name", "_id")) and _slug(item.value) == address.split(".")[-1]:
            continue
        value = None if kind == "block" else written(kind, item.value)
        if (value is None) == (kind == "block") and value != seen.now(item.setting):
            settings[item.setting] = AskedSetting(address=address, setting=name, value=value, asked=item.words[:200])
    return tuple(settings.values())


async def notice(
    model: Model, library: Library, request: str, intent: IntentSpec | None, likely: Iterable[str] = ()
) -> tuple[Beyond, tuple[ModelUse, ...]]:
    parts = intent.resources if intent else ()
    seen = Noticing(library.provider, request, planned(library, intent), parts, likely)
    if not (seen.types or seen.settings) or not seen.worth_asking:
        return Beyond(), ()
    finished, use = await ask(model, prompt("notice", seen.question(), seen.form()))
    try:
        rest = Rest.model_validate_json(finished.text)
    except ValidationError as error:
        raise ModelUnavailable("The model did not return a readable answer") from error
    return Beyond(_extras(seen, rest.resources), _settings(seen, rest.settings)), (use,)
