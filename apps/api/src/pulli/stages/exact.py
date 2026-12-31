import re
from collections.abc import Iterable

from pulli import hcl, managed
from pulli.intent import AskedSetting, Extra, Required
from pulli.provider import Provider, distinctive, said_in
from pulli.screen import refused_kind
from pulli.stages import naming
from pulli.stages.notice import MOST_KINDS, MOST_SETTINGS, Beyond, written
from pulli.stages.phrases import CACHE, CACHE_GROUP, is_a_redis_group, misheard, settings_said

NETWORK, PEERING, ROLE = "aws_vpc", "aws_vpc_peering_connection", "aws_iam_role"
GIVEN = (
    r"\s*(?:\b(?:is|be|set|to|as|of|value|should|with|a|an|the)\b\s*)*[=:]?\s*"
    r"(?:\((?P<aside>[^()]{1,80})\)|[\"'“`](?P<quoted>[^\"'”`]{1,80})[\"'”`]|(?P<plain>[A-Za-z0-9][\w./:-]*))"
)
ONE_WORD = {"description", "id", "name", "policy", "tags"}
QUOTED_VALUE = r"[\"'“`]([^\"'”`]{1,80})[\"'”`]"
A_VALUE = r"[\w./:-]*[\d./_-][\w./:-]*|true|false|enabled|disabled"
NOT_LITERAL = ("_id", "_ids", "_arn", "_arns", "password", "_prefix")
ADDRESSES = r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}(?!\d|\.\d)"


def _more(kind: str, said: Iterable[naming.Said]) -> list[Extra]:
    return [Extra(type=kind, name=naming.label_of(item.name), asked=item.name[:200]) for item in said]


def _named_extras(request: str, homes: list[str], extras: list[Extra], kinds: set[str]) -> list[Extra]:
    said = naming.names_said(request)
    for kind in dict.fromkeys(item.type for item in extras):
        named = naming.names_of(said, kind, kinds)
        mine = [at for at, item in enumerate(extras) if item.type == kind]
        names = naming.in_their_place([extras[at].name for at in mine], named)
        for at, name in zip(mine, names, strict=True):
            extras[at] = extras[at].model_copy(update={"name": naming.label_of(name)})
        extras += _more(kind, naming.not_there(names, named))
        if named:
            elsewhere = {naming.label_of(item.name) for item in said if item not in named}
            wrong = [extras[at] for at in mine[1:] if any(_begins(extras[at].name, other) for other in elsewhere)]
            extras = [item for item in extras if item not in wrong]
    if NETWORK in kinds:
        labels = [home.split(".")[1] for home in homes if home.startswith(f"{NETWORK}.")]
        extras = [*_more(NETWORK, naming.not_there(labels, naming.names_of(said, NETWORK, kinds))), *extras]
    return extras


def _by_their_kind(provider: Provider, said: Iterable[naming.Said], kinds: set[str]) -> list[Extra]:
    found: dict[str, Extra] = {}
    for item in said:
        spoken = [f"aws_{'_'.join(item.words[at:])}" for at in range(len(item.words) - 1)]
        kind = next((name for name in spoken if name in provider.kinds and name.count("_") > 1), None)
        if kind and kind not in kinds and not kind.startswith("aws_iam_") and refused_kind(kind) is None:
            found.setdefault(kind, Extra(type=kind, name=naming.label_of(item.name), asked=item.name[:200]))
    return list(found.values())


def _begins(name: str, other: str) -> bool:
    return name == other or name.startswith(f"{other}_")


def _as_many(request: str, homes: list[str], extras: list[Extra]) -> list[Extra]:
    for kind in dict.fromkeys([NETWORK, *(item.type for item in extras)]):
        labels = [home.split(".")[1] for home in homes if home.startswith(f"{kind}.")]
        labels += [item.name for item in extras if item.type == kind]
        wanted = 2 if kind == NETWORK and any(item.type == PEERING for item in extras) else 1
        wanted = max(wanted, naming.count_of(request, kind))
        for number in range(len(labels) + 1, wanted + 1 if labels else 0):
            first = re.sub(r"_?\d$", "", labels[0])[:36]
            extra = Extra(type=kind, name=f"{first}_{number}", asked=naming.words_for(request, kind))
            extras = [extra, *extras] if kind == NETWORK else [*extras, extra]
    return extras


def _tagged(request: str, homes: list[str], beyond: Beyond) -> Beyond:
    found = naming.tag_in(request)
    if found is None:
        return beyond
    sentence, key, text = found
    kinds = {home.split(".")[0] for home in [*homes, *(item.address for item in beyond.extras)]}
    spoken = {kind: at for kind in kinds if (at := naming.place_in(sentence, kind)) is not None}
    first = min(spoken.values(), default=0)
    several = re.search(r"\bboth\b|\ball\b|\beach\b", sentence, re.IGNORECASE)
    meant = {kind for kind, at in spoken.items() if several or at == first}
    extras = [item.address for item in beyond.extras if item.type in meant]
    if not extras:
        return beyond
    kept = [item for item in beyond.settings if item.setting != "tags" or item.address.split(".")[0] in meant]
    value, have = f"{{ {hcl.quoted(key)} = {hcl.quoted(text)} }}", {item.id for item in kept}
    tags = [AskedSetting(address=home, setting="tags", value=value, asked=text[:200]) for home in extras]
    return beyond._replace(settings=(*kept, *(item for item in tags if item.id not in have))[:MOST_SETTINGS])


def _attached(policies: list[str], homes: list[str]) -> list[Extra]:
    role = next(home.split(".")[1] for home in homes if home.startswith(f"{ROLE}."))
    names = [role, *(f"{role[:37]}_{number}" for number in range(2, len(policies) + 1))]
    return [Extra(type=managed.ATTACHMENT, name=name, asked=it) for name, it in zip(names, policies, strict=True)]


def _given(sentence: str, name: str, kind: str) -> tuple[str, str] | None:
    if "_" not in name:
        found = re.search(rf"\b{name}\s+(?:to|is|=|:)\s+{QUOTED_VALUE}", sentence)
        text = written(kind, found[1]) if found else None
        return (text, found[0][:200]) if found and text else None
    said = "[ _-]".join(name.removesuffix("s").split("_"))
    found = re.search(rf"\b(?P<name>{said})s?\b{GIVEN}", sentence, re.IGNORECASE)
    if found is None:
        return None
    value = found["quoted"] or found["aside"] or found["plain"].rstrip(".,;:")
    certain = found["quoted"] or "_" in found["name"] or re.fullmatch(A_VALUE, value, re.IGNORECASE)
    if not certain and not (found["aside"] and "string" in kind.split(" ")[1:]):
        return None
    text = written(kind, value)
    return (text, found[0][:200]) if text else None


def _literal(provider: Provider, request: str, homes: Iterable[str]) -> list[AskedSetting]:
    found: dict[str, AskedSetting] = {}
    homes = list(homes)
    for sentence in re.split(naming.SENTENCE, request):
        said = said_in(sentence)
        near: dict[str, tuple[str, str]] = {}
        for home in sorted(homes, key=lambda home: _share(home.split(".")[0], said), reverse=True):
            of_kind = home.split(".")[0]
            old = {name: kind for name, kind in provider.old(of_kind).items() if name in sentence}
            for name, kind in {**old, **provider.top(of_kind)}.items():
                if ("_" in name or name not in ONE_WORD) and not name.endswith(NOT_LITERAL):
                    near.setdefault(name, (home, kind))
        for name, (home, kind) in near.items():
            if given := _given(sentence, name, kind):
                asked = AskedSetting(address=home, setting=name, value=given[0], asked=given[1])
                found.setdefault(asked.id, asked)
    return list(found.values())


def _counted(provider: Provider, request: str, homes: Iterable[str]) -> list[AskedSetting]:
    found: list[AskedSetting] = []
    for home in homes:
        for name, kind in provider.top(home.split(".")[0]).items():
            thing = re.fullmatch(r"(?:number_of|num)_(\w+?)s?|(\w+?)_count", name)
            if kind != "number" or thing is None:
                continue
            words = (thing[1] or thing[2]).replace("_", "[ -]").replace("broker[ -]node", "brokers?(?: node)?")
            if said := re.search(rf"\b(\d{{1,3}}|{'|'.join(naming.COUNTS)})\s+(?:{words})s?\b", request, re.IGNORECASE):
                value = str(naming.COUNTS.get(said[1].lower()) or said[1])
                found.append(AskedSetting(address=home, setting=name, value=value, asked=said[0]))
    return found


def _share(kind: str, said: set[str]) -> tuple[float, int]:
    words = set(distinctive(kind))
    return len(words & said) / len(words), len(words & said)


def _with_its_group(provider: Provider, request: str, beyond: Beyond) -> Beyond:
    if not is_a_redis_group(request) or not any(item.type == CACHE for item in beyond.extras):
        return beyond
    groups = [item for item in beyond.extras if item.type == CACHE_GROUP]
    others = [item for item in beyond.extras if item.type != CACHE]
    caches = [item for item in beyond.extras if item.type == CACHE]
    extras = others if groups else [*others, *(item.model_copy(update={"type": CACHE_GROUP}) for item in caches)]
    known = provider.top(CACHE_GROUP)
    moved = (
        item.model_copy(update={"address": item.address.replace(CACHE, CACHE_GROUP)})
        if item.address.startswith(f"{CACHE}.")
        else item
        for item in beyond.settings
        if not item.address.startswith(f"{CACHE}.") or (item.setting in known and not groups)
    )
    return beyond._replace(extras=tuple(extras), settings=tuple(moved))


def with_exact_names(
    provider: Provider, request: str, parts: Iterable[Required], beyond: Beyond, plan: Iterable[str] = ()
) -> Beyond:
    beyond = _with_its_group(provider, request, beyond)
    said = naming.names_said(request)
    homes = [part.address for part in parts]
    kinds = {*(home.split(".")[0] for home in homes), *(item.type for item in beyond.extras)}
    settings = {item.id: item for item in beyond.settings}
    for home in homes:
        kind, label = home.split(".")
        for item in naming.names_of(said, kind, kinds):
            if naming.label_of(item.name) == label and (exact := naming.exact_name(kind, home, item)):
                settings[exact.id] = exact
    heard = [item for item in beyond.extras if not misheard(request, item)]
    heard += _by_their_kind(provider, said, kinds)
    extras = _as_many(request, homes, _named_extras(request, homes, heard, kinds | {item.type for item in heard}))
    if policies := managed.policies_in(request) if any(home.startswith(f"{ROLE}.") for home in homes) else []:
        extras = [*_attached(policies, homes), *(item for item in extras if item.type != managed.ATTACHMENT)]
        settings = {name: item for name, item in settings.items() if not name.startswith(f"{ROLE}_policy.")}
    every = dict.fromkeys([*homes, *plan, *(item.address for item in extras)])
    for item in [
        *settings_said(request, every),
        *_counted(provider, request, every),
        *_literal(provider, request, every),
    ]:
        settings.setdefault(item.id, item)
    networks = [item.address for item in extras if item.type == NETWORK]
    ranges_said = re.findall(ADDRESSES, request)
    if networks and len(ranges_said) == len(networks) + 1:
        for home, value in zip(
            [*(home for home in homes if home.startswith(NETWORK)), *networks], ranges_said, strict=False
        ):
            asked = AskedSetting(address=home, setting="cidr_block", value=hcl.quoted(value), asked=value)
            settings[asked.id] = asked
    once = {item.address: item for item in extras if item.address not in homes}
    return _tagged(
        request,
        homes,
        beyond._replace(extras=tuple(once.values())[:MOST_KINDS], settings=tuple(settings.values())[:MOST_SETTINGS]),
    )
