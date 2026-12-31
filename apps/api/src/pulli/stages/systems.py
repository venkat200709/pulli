import re

from pulli import hcl

USUAL = r"\bal2023-ami-2023\.\*-(x86_64|arm64)"
USUAL_PARAMETER = r"/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-(x86_64|arm64)"
UBUNTU = {
    "18.04": "hvm-ssd/ubuntu-bionic",
    "20.04": "hvm-ssd/ubuntu-focal",
    "22.04": "hvm-ssd/ubuntu-jammy",
    "24.04": "hvm-ssd-gp3/ubuntu-noble",
}
CANONICAL, DEBIAN, RED_HAT = "099720109477", "136693071363", "309956199498"
A_MACHINE = r"instances?|servers?|machines?|vms?|amis?|ec2|images?"
WINDOWS = (
    rf"\bwindows(?: server)?(?: \d{{4}})? (?:{A_MACHINE})\b|\bwindows server\b|"
    rf"\b(?:{A_MACHINE})[^.;]{{0,30}}\b(?:on|runs|running|with)\s+(?:microsoft\s+)?windows\b"
)
RED = r"\b(?:rhel|red ?hat)\b"
SECOND_AMAZON = r"\b(?:amazon linux 2|al2|amzn2)(?!\s*0?23|\d)\b"


def _number(request: str, words: str, form: str, usual: str) -> str:
    found = re.search(rf"\b(?:{words})\b[^.;\n]{{0,30}}?\b({form})\b", request, re.IGNORECASE)
    return found[1] if found else usual


def image(request: str, arm: bool = False) -> tuple[str, str, str] | None:
    chip, processor = ("arm64", "arm64") if arm else ("amd64", "x86_64")
    if re.search(r"\bubuntu\b", request, re.IGNORECASE):
        version = _number(request, "ubuntu", r"\d\d\.\d\d", "24.04")
        disk = "ebs-gp2" if version < "23" else "ebs-gp3"
        name = f"{UBUNTU.get(version, 'hvm-ssd-gp3/ubuntu-*')}-{version}-{chip}-server-*"
        place = f"/aws/service/canonical/ubuntu/server/{version}/stable/current/{chip}/hvm/{disk}/ami-id"
        return CANONICAL, f"ubuntu/images/{name}", place
    if re.search(r"\bdebian\b", request, re.IGNORECASE):
        version = _number(request, "debian", r"1\d", "12")
        return DEBIAN, f"debian-{version}-{chip}-*", f"/aws/service/debian/release/{version}/latest/{chip}"
    if re.search(RED, request, re.IGNORECASE):
        return RED_HAT, f"RHEL-{_number(request, 'rhel|linux', '[89]|10', '9')}.*_HVM-*-{processor}-*", ""
    if re.search(WINDOWS, request, re.IGNORECASE) and not arm:
        name = f"Windows_Server-{_number(request, 'windows', '20(?:16|19|22|25)', '2022')}-English-Full-Base"
        return "amazon", f"{name}-*", f"/aws/service/ami-windows-latest/{name}"
    if re.search(SECOND_AMAZON, request, re.IGNORECASE):
        name = "amzn2-ami-kernel-5.10-hvm-"
        return "amazon", f"{name}*-{processor}-gp2", f"/aws/service/ami-amazon-linux-latest/{name}{processor}-gp2"
    return None


def with_system(code: str, request: str) -> str:
    for block in reversed(hcl.blocks(code)):
        text = block.text
        if block.labels[:1] == ("aws_ami",) and (usual := re.search(USUAL, text)):
            if found := image(request, usual[1] == "arm64"):
                text = text.replace(usual[0], found[1]).replace('["amazon"]', f'["{found[0]}"]')
        elif usual := re.search(USUAL_PARAMETER, text):
            found = image(request, usual[1] == "arm64")
            text = text.replace(usual[0], found[2]) if found and found[2] else text
        code = code[: block.start] + text + code[block.end :]
    return code
