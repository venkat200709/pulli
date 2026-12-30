from typing import Literal

from pulli.shapes import Frozen

Role = Literal["owner", "engineer", "reviewer", "viewer"]
Right = Literal["read", "try", "build", "review", "own"]
RIGHTS: dict[Role, frozenset[Right]] = {
    "owner": frozenset({"read", "try", "build", "review", "own"}),
    "engineer": frozenset({"read", "try", "build"}),
    "reviewer": frozenset({"read", "review"}),
    "viewer": frozenset({"read"}),
}
GUEST: frozenset[Right] = frozenset({"read", "try"})
HOME = "home"


class Seat(Frozen):
    person: int
    login: str
    name: str | None
    workspace: str
    workspace_name: str
    role: Role
    guest: bool = False

    @property
    def rights(self) -> frozenset[Right]:
        return GUEST if self.guest else RIGHTS[self.role]

    def may(self, right: Right) -> bool:
        return right in self.rights
