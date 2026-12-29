from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from pulli.shapes import Frozen


class Sensitivity(StrEnum):
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"


class KeepsVersions(Frozen):
    kind: Literal["keeps_versions"] = "keeps_versions"

    def __str__(self) -> str:
        return "keep old versions of its objects"


class ExpiresAfter(Frozen):
    kind: Literal["expires_after"] = "expires_after"
    days: int = Field(ge=1, le=36500)

    def __str__(self) -> str:
        return f"delete objects after {self.days} days"


class ExpiresEverything(Frozen):
    kind: Literal["expires_everything"] = "expires_everything"
    days: int = Field(ge=1, le=36500)

    def __str__(self) -> str:
        return f"delete objects after {self.days} days, and old versions {self.days} days after they are replaced"


class OwnKey(Frozen):
    kind: Literal["own_key"] = "own_key"

    def __str__(self) -> str:
        return "use its own KMS key"


Job = Annotated[KeepsVersions | ExpiresAfter | ExpiresEverything | OwnKey, Field(discriminator="kind")]
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Region = Annotated[str, Field(pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")]


class Required(Frozen):
    type: Literal["aws_s3_bucket"] = "aws_s3_bucket"
    name: Name
    purpose: str = Field(max_length=120)
    keeps_versions: bool = False
    expires_after_days: int | None = Field(default=None, ge=1, le=36500)

    @property
    def address(self) -> str:
        return f"{self.type}.{self.name}"


class Assumption(Frozen):
    field: str
    because: str


class IntentSpec(Frozen):
    title: str = Field(pattern=r"^[a-z0-9]([a-z0-9-]{0,38}[a-z0-9])?$")
    resources: tuple[Required, ...] = Field(min_length=1, max_length=5)
    sensitivity: Sensitivity
    exposure: Literal["private"] = "private"
    region: Region
    assumptions: tuple[Assumption, ...] = ()

    @model_validator(mode="after")
    def names_are_unique(self) -> Self:
        if len({item.address for item in self.resources}) != len(self.resources):
            raise ValueError("two resources share a name")
        return self

    @property
    def addresses(self) -> tuple[str, ...]:
        keys = self.resources if self.sensitivity is Sensitivity.CONFIDENTIAL else ()
        return (*(item.address for item in self.resources), *(f"aws_kms_key.{item.name}" for item in keys))

    def jobs(self, resource: Required) -> tuple[Job, ...]:
        jobs: list[Job] = []
        if resource.keeps_versions:
            jobs.append(KeepsVersions())
        if resource.expires_after_days:
            expires = ExpiresEverything if resource.keeps_versions else ExpiresAfter
            jobs.append(expires(days=resource.expires_after_days))
        if self.sensitivity is Sensitivity.CONFIDENTIAL:
            jobs.append(OwnKey())
        return tuple(jobs)


class Choice(Frozen):
    id: str
    label: str


class Question(Frozen):
    id: str
    text: str
    choices: tuple[Choice, ...]


class Outside(Frozen):
    needs: tuple[str, ...]
    message: str
