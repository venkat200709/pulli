import re
from ipaddress import IPv4Network, ip_network
from itertools import combinations

from pulli import hcl

LITERAL = re.compile(r'(?<=")\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}(?=")')
SMALLEST = 28


def network(text: str) -> IPv4Network | None:
    try:
        found = ip_network(text.strip().strip('"'))
    except ValueError:
        return None
    return found if isinstance(found, IPv4Network) else None


def _own(block: hcl.Block) -> IPv4Network | None:
    place = hcl.settings(block.text).get("cidr_block")
    return network(block.text[place[0] : place[1]]) if place else None


def moved(code: str, before: IPv4Network, after: IPv4Network) -> str:
    deeper = after.prefixlen - before.prefixlen

    def one(found: re.Match[str]) -> str:
        inside = network(found[0])
        if inside is None or not inside.subnet_of(before):
            return found[0]
        prefix = min(max(inside.prefixlen + deeper, after.prefixlen), 32)
        offset = int(inside.network_address) - int(before.network_address)
        offset = offset >> deeper if deeper > 0 else offset
        return str(IPv4Network((int(after.network_address) + offset, prefix), strict=False))

    return LITERAL.sub(one, code)


def impossible(code: str) -> list[str]:
    networks: dict[str, IPv4Network] = {}
    subnets: dict[str, tuple[str, IPv4Network]] = {}
    blocks = hcl.blocks(code)
    for block in blocks:
        if block.kind == "resource" and (own := _own(block)):
            if block.labels[0] == "aws_vpc":
                networks[block.address] = own
            if block.labels[0] == "aws_subnet":
                home = next(
                    (it.address for it in blocks if hcl.mentions(block, it.address) and it.labels[:1] == ("aws_vpc",)),
                    "",
                )
                subnets[block.address] = (home, own)
    found = [
        f"{name} is outside the addresses of {home}"
        for name, (home, own) in subnets.items()
        if home in networks and not own.subnet_of(networks[home])
    ]
    found += [f"{name} is smaller than AWS allows" for name, (_, own) in subnets.items() if own.prefixlen > SMALLEST]
    return found + [
        f"{one} and {other} share addresses"
        for (one, (home, mine)), (other, (beside, theirs)) in combinations(subnets.items(), 2)
        if home == beside and mine.overlaps(theirs)
    ]
