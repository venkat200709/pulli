import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from pulli import hcl
from pulli.intent import AskedSetting

QUOTED = r"[\"“”`]([^\"“”`\n]{1,80})[\"“”`]|(?<!\w)'([^'\n]{1,80})'(?!\w)"
PLAIN = r"\b(?:named|called)\s+(?![\"“'`])([A-Za-z][\w.-]*\w)"
SENTENCE = r"[.;!?](?=\s|$)|\n"
BETWEEN = {
    *("a", "an", "as", "attribute", "be", "being", "bucket's", "called", "equal", "exact", "exactly", "has", "have"),
    *("having", "identifier", "is", "it", "its", "label", "labeled", "labelled", "name", "named", "names", "naming"),
    *("of", "resource", "set", "should", "the", "to", "using", "whose", "with", "and", "or", "terraform"),
    *("custom", "following", "given", "new", "specific", "specified", "unique"),
}
MANAGED = r"^(?:Amazon|AWS)\w+(?:Policy|Access|Role)$|^arn:"
ALWAYS_WITH_S = {"access", "alias", "aws", "dns", "ecs", "efs", "eks", "kinesis", "kms", "options", "rds", "sns", "sqs"}
COUNTS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "both": 2}
TAG = r"\btag\w*\b[^.;\"“”]*?(?:\b(?P<key>[A-Za-z][\w:-]*)\s*[=:]\s*)?[\"“](?P<value>[^\"“”]{1,120})[\"”]"
PLURALS = {"policies": "policy", "repositories": "repository", "addresses": "address"}
SAME = {
    "aws_db_instance": ("database", "db", "rds instance", "rds", "db instance"),
    "aws_instance": ("server", "instance", "machine", "vm", "ec2"),
    "aws_iam_group": ("group", "team"),
    "aws_vpc": ("network", "vpc"),
    "aws_efs_file_system": ("file system", "efs", "folder"),
    "aws_cloudtrail": ("trail", "cloudtrail"),
    "aws_lambda_function": ("lambda", "function"),
    "aws_lb": ("load balancer", "alb", "nlb"),
    "aws_kms_key": ("kms key", "encryption key"),
}
EXACT = {
    "aws_cloudtrail": "name",
    "aws_db_instance": "identifier",
    "aws_iam_group": "name",
    "aws_iam_role": "name",
    "aws_s3_bucket": "bucket",
}
HYPHENS_ONLY = {"aws_db_instance", "aws_s3_bucket"}
BY_TAG = {"aws_efs_file_system", "aws_instance", "aws_vpc"}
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
NOT_THIS = {"hash", "partition", "primary", "range", "sort", "assume", "inline", "managed", "trust"}
LABEL = r"[a-z][a-z0-9_]{0,39}"


@dataclass(frozen=True)
class Said:
    words: tuple[str, ...]
    name: str
    exact: bool

    def of(self, kind: str) -> int:
        spoken = " ".join(self.words)
        names = _spoken_as(kind)
        fits = [item for item in names if spoken == item or spoken.endswith(f" {item}")]
        before = spoken.removesuffix(max(fits, key=len)).split() if fits else []
        return 0 if before and before[-1] in NOT_THIS else max((len(item) for item in fits), default=0)


def _single(word: str) -> str:
    if word in PLURALS or word in ALWAYS_WITH_S:
        return PLURALS.get(word, word)
    return word.removesuffix("s") if not word.endswith(("ss", "us", "is")) else word


def names_said(request: str) -> list[Said]:
    found: list[Said] = []
    begins, before = 0, ()
    places = [*re.finditer(QUOTED, request), *re.finditer(PLAIN, request)]
    for place in sorted(places, key=lambda item: item.start()):
        name = next(item for item in place.groups() if item)
        quoted = place[0][0] in "\"“”`'"
        gap = request[begins : place.start()]
        cut = re.split(SENTENCE, gap)
        words = [_single(word) for word in re.findall(r"[a-z0-9][\w'-]*|=", cut[-1].lower())]
        between: list[str] = []
        while words and (words[-1] in BETWEEN or words[-1] == "="):
            between.append(words.pop())
        first = len(cut) == 1 and not words
        spoken = before if first and before else tuple(words[-5:])
        begins, before = place.end(), spoken
        if spoken and between[:1] != ["with"] and not re.search(MANAGED, name):
            found.append(Said(spoken, name.strip(" .,;:"), quoted or not {"name", "="}.isdisjoint(between)))
    return found


def label_of(name: str) -> str:
    return re.sub(r"^[0-9_]+", "", re.sub(r"[^a-z0-9]+", "_", name.lower())).strip("_")[:40].strip("_")


def _spoken_as(kind: str) -> set[str]:
    words = kind.removeprefix("aws_").split("_")
    return {*(" ".join(words[at:]) for at in range(len(words))), *SAME.get(kind, ())}


def count_of(request: str, kind: str) -> int:
    words = "|".join(re.escape(item) for item in sorted(_spoken_as(kind), key=len, reverse=True))
    found = re.search(rf"\b({'|'.join(COUNTS)}|[2-6])\s+(?:[\w-]+\s+){{0,3}}?(?:{words})s\b", request, re.IGNORECASE)
    return (COUNTS.get(found[1].lower()) or int(found[1])) if found else 1


def words_for(request: str, kind: str) -> str:
    words = "|".join(re.escape(item) for item in sorted(_spoken_as(kind), key=len, reverse=True))
    found = re.search(rf"(?:[\w-]+\s+){{0,3}}?(?:{words})s?\b", request, re.IGNORECASE)
    return found[0][:200] if found else kind.removeprefix("aws_").replace("_", " ")


def tag_in(request: str) -> tuple[str, str, str] | None:
    for sentence in re.split(SENTENCE, request):
        if found := re.search(TAG, sentence, re.IGNORECASE):
            return sentence, found["key"] or "Name", found["value"]
    return None


def place_in(sentence: str, kind: str) -> int | None:
    words = [_single(word) for word in re.findall(r"[a-z0-9][\w-]*", sentence.lower().replace("-", " "))]
    spoken = f" {' '.join(words)} "
    names = [item for item in _spoken_as(kind) if " " in item or item in SAME.get(kind, ())]
    return min((at for item in names if (at := spoken.find(f" {item} ")) >= 0), default=None)


def names_of(said: Iterable[Said], kind: str, kinds: Iterable[str]) -> list[Said]:
    others = [other for other in kinds if other != kind]
    mine = [it for it in said if (fits := it.of(kind)) and all(it.of(other) <= fits for other in others)]
    return [item for item in {it.name: it for it in mine}.values() if re.fullmatch(LABEL, label_of(item.name))]


def in_their_place(now: Sequence[str], said: Sequence[Said]) -> list[str]:
    labels = [label_of(item.name) for item in said]
    taken = {label_of(name) for name in now}
    free = iter([label for label in labels if label not in taken])
    return [name if label_of(name) in labels else next(free, name) for name in now]


def not_there(names: Iterable[str], said: Iterable[Said]) -> list[Said]:
    have = {label_of(name) for name in names}
    return [item for item in said if label_of(item.name) not in have]


def exact_name(kind: str, address: str, said: Said) -> AskedSetting | None:
    if not said.exact:
        return None
    name = said.name.replace("_", "-").lower() if kind in HYPHENS_ONLY else said.name
    if kind in EXACT:
        return AskedSetting(address=address, setting=EXACT[kind], value=hcl.quoted(name), asked=said.name[:200])
    if kind in BY_TAG:
        value = f'{{ "Name" = {hcl.quoted(name)} }}'
        return AskedSetting(address=address, setting="tags", value=value, asked=said.name[:200])
    return None
