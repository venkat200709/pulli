import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal, Protocol

from pulli.library import Library
from pulli.sandbox import SandboxUnavailable, docker
from pulli.settings import Settings

EmulatorName = Literal["AWS Emulator", "LocalStack"]

IDLE_SECONDS = 900
PULL_SECONDS = 400
CONNECTION = "/connection/9297"
DECLARED = re.compile(r'^resource "(aws_\w+)"', re.MULTILINE)
ON_LOCALSTACK = frozenset(
    {
        "aws_iam_account_password_policy",
        "aws_iam_group",
        "aws_iam_group_policy",
        "aws_iam_role",
        "aws_iam_role_policy",
        "aws_kms_alias",
        "aws_kms_key",
        "aws_s3_bucket",
        "aws_s3_bucket_lifecycle_configuration",
        "aws_s3_bucket_logging",
        "aws_s3_bucket_policy",
        "aws_s3_bucket_public_access_block",
        "aws_s3_bucket_server_side_encryption_configuration",
        "aws_s3_bucket_versioning",
    }
)


@dataclass(frozen=True)
class Place:
    watch: str
    emulator: str
    watcher: str
    shared: str
    label: tuple[str, str]


class Emulator(Protocol):
    name: EmulatorName
    gone: str
    reach: dict[str, Any]

    async def start(self, place: Place) -> tuple[str, ...]: ...

    async def version(self) -> str: ...


async def done(*args: str, given: bytes | None = None, seconds: float = 60) -> str:
    code, said, error = await docker(*args, given=given, seconds=seconds)
    if code:
        raise SandboxUnavailable(error.strip()[-300:] or "Docker refused a command")
    return said.strip()


class AwsEmulator:
    name: EmulatorName = "AWS Emulator"
    gone = "AWS Emulator stopped by itself"

    def __init__(self, image: str) -> None:
        self.image = image
        self.reach = {
            "endpoint": "https://127.0.0.1:9297",
            "provider": {
                "shared_credentials_files": [f"{CONNECTION}/emulator_credentials"],
                "custom_ca_bundle": f"{CONNECTION}/ca.pem",
            },
            "client": {"verify": f"{CONNECTION}/ca.pem"},
            "environment": {"AWS_SHARED_CREDENTIALS_FILE": f"{CONNECTION}/emulator_credentials"},
        }

    async def start(self, place: Place) -> tuple[str, ...]:
        await done(
            *("run", "--detach", "--rm", "--init", "--name", place.emulator, *place.label, "--network", "none"),
            *("--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "512"),
            *("--cpus", "2", "--memory", "2g", "--memory-swap", "2g"),
            *("--volume", f"{place.shared}:/home/emulator/.aws/emulator"),
            *(self.image, "--idle-timeout", str(IDLE_SECONDS)),
        )
        return ("--network", f"container:{place.emulator}", "--volume", f"{place.shared}:/connection:ro")

    async def version(self) -> str:
        said = await done("run", "--rm", "--network", "none", self.image, "--version")
        return said.splitlines()[0].removeprefix("Version:").strip()


class LocalStack:
    name: EmulatorName = "LocalStack"
    gone = "LocalStack stopped by itself. Its token may be missing or wrong, or it could not reach the internet"

    def __init__(self, image: str, token: str) -> None:
        self.image = image
        self.token = token
        self.reach = {
            "endpoint": "http://emulator:4566",
            "provider": {"access_key": "test", "secret_key": "test"},
            "client": {"aws_access_key_id": "test", "aws_secret_access_key": "test"},
            "environment": {},
        }

    async def start(self, place: Place) -> tuple[str, ...]:
        settings = {"DISABLE_EVENTS": "1", "SKIP_SSL_CERT_DOWNLOAD": "1", "DNS_ADDRESS": "0"}
        if self.token:
            settings["LOCALSTACK_AUTH_TOKEN"] = self.token
        await done("network", "create", "--internal", *place.label, place.shared)
        await done(
            *("run", "--detach", "--rm", "--name", place.emulator, *place.label, "--env-file", "/dev/stdin"),
            *("--security-opt", "no-new-privileges", "--pids-limit", "1024"),
            *("--cpus", "2", "--memory", "3g", "--memory-swap", "3g", self.image),
            given="".join(f"{name}={value}\n" for name, value in settings.items()).encode(),
            seconds=PULL_SECONDS,
        )
        await done("network", "connect", "--alias", "emulator", place.shared, place.emulator)
        return ("--network", place.shared)

    async def version(self) -> str:
        return self.image.split("@")[0].rpartition(":")[2]


def chosen(settings: Settings) -> Emulator:
    if settings.emulator == "localstack":
        return LocalStack(settings.localstack_image, settings.localstack_token.get_secret_value())
    return AwsEmulator(settings.emulator_image)


@cache
def _built(home: Path) -> frozenset[str]:
    return frozenset(kind for path in home.glob("*/*.tf") for kind in DECLARED.findall(path.read_text()))


def untried(library: Library, name: EmulatorName, kinds: Iterable[str]) -> list[str]:
    built = _built(library.patterns.home)
    return sorted(set(kinds) - (built if name == "AWS Emulator" else built & ON_LOCALSTACK))
