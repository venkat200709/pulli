from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from pulli.dots import Dot
from pulli.repair_rule import Judged, Problem
from pulli.shapes import Frozen, types_of


class StackSaved(Frozen):
    type: Literal["stack.saved"] = "stack.saved"
    run: str
    name: str


class StackChecking(Frozen):
    type: Literal["stack.checking"] = "stack.checking"
    because: tuple[str, ...]


class StackChecked(Frozen):
    type: Literal["stack.checked"] = "stack.checked"
    because: tuple[str, ...]
    tools: dict[str, str]
    dots: tuple[Dot, ...]
    judged: Judged | None
    problems: tuple[Problem, ...] = ()
    opened: tuple[str, ...] = ()
    closed: tuple[str, ...] = ()
    joined: tuple[str, ...] = ()
    gone: tuple[str, ...] = ()


class StackNotChecked(Frozen):
    type: Literal["stack.not_checked"] = "stack.not_checked"
    message: str
    next_step: str


class StackNotified(Frozen):
    type: Literal["stack.notified"] = "stack.notified"
    host: str
    sent: bool


class StackExcepted(Frozen):
    type: Literal["stack.excepted"] = "stack.excepted"
    dot: str
    title: str
    resource: str
    owner: str
    approved_by: str
    expires: date


class StackExceptionEnded(Frozen):
    type: Literal["stack.exception_ended"] = "stack.exception_ended"
    dot: str
    title: str
    resource: str
    ended_by: str | None = Field(default=None, description="Nobody, when the exception ran out by itself")


class StackRemoved(Frozen):
    type: Literal["stack.removed"] = "stack.removed"


class Setting(Frozen):
    name: str
    before: str | None
    after: str | None


class Change(Frozen):
    resource: str
    how: Literal["changed", "deleted"]
    settings: tuple[Setting, ...] = ()


class LeftOut(Frozen):
    resource: str
    why: str


class WatchStarted(Frozen):
    type: Literal["watch.started"] = "watch.started"
    stack: str
    emulator: str


class WatchDeploying(Frozen):
    type: Literal["watch.deploying"] = "watch.deploying"
    parts: int


class PartReady(Frozen):
    type: Literal["watch.part_ready"] = "watch.part_ready"
    resource: str
    seconds: float


class WatchDeployed(Frozen):
    type: Literal["watch.deployed"] = "watch.deployed"
    seconds: float
    dots: tuple[Dot, ...]
    judged: Judged
    left_out: tuple[LeftOut, ...] = ()
    added: tuple[str, ...] = ()
    unproven: tuple[str, ...] = ()


class WatchAsked(Frozen):
    type: Literal["watch.asked"] = "watch.asked"
    wish: Literal["make_public", "put_back", "stop"]
    resource: str | None = None


class BucketOpened(Frozen):
    type: Literal["watch.bucket_opened"] = "watch.bucket_opened"
    resource: str


class PutBack(Frozen):
    type: Literal["watch.put_back"] = "watch.put_back"
    judged: Judged
    seconds: float


class WatchChanged(Frozen):
    type: Literal["watch.changed"] = "watch.changed"
    changes: tuple[Change, ...]
    judged: Judged
    opened: tuple[str, ...]
    seconds: float


class WishRefused(Frozen):
    type: Literal["watch.refused"] = "watch.refused"
    message: str
    next_step: str


class WatchEnded(Frozen):
    type: Literal["watch.ended"] = "watch.ended"
    because: str
    failed: bool = False


StackPayload = Annotated[
    StackSaved
    | StackChecking
    | StackChecked
    | StackNotChecked
    | StackNotified
    | StackExcepted
    | StackExceptionEnded
    | StackRemoved,
    Field(discriminator="type"),
]
WatchPayload = Annotated[
    WatchStarted
    | WatchDeploying
    | PartReady
    | WatchDeployed
    | WatchAsked
    | BucketOpened
    | PutBack
    | WatchChanged
    | WishRefused
    | WatchEnded,
    Field(discriminator="type"),
]
STACK_TYPES, WATCH_TYPES = types_of(StackPayload), types_of(WatchPayload)
stack_payloads: TypeAdapter[StackPayload] = TypeAdapter(StackPayload)
watch_payloads: TypeAdapter[WatchPayload] = TypeAdapter(WatchPayload)


class StackEvent(Frozen):
    stack: str
    seq: int
    at: datetime
    payload: StackPayload


class WatchEvent(Frozen):
    watch: str
    seq: int
    at: datetime
    payload: WatchPayload
