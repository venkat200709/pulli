from typing import Literal

from pulli.shapes import Frozen

Role = Literal["owner", "engineer", "reviewer", "viewer"]
Right = Literal["read", "build", "review", "own"]
RIGHTS: dict[Role, frozenset[Right]] = {
    "owner": frozenset({"read", "build", "review", "own"}),
    "engineer": frozenset({"read", "build"}),
    "reviewer": frozenset({"read", "review"}),
    "viewer": frozenset({"read"}),
}
HOME = "home"


class Seat(Frozen):
    person: int
    login: str
    name: str | None
    workspace: str
    workspace_name: str
    role: Role

    def may(self, right: Right) -> bool:
        return right in RIGHTS[self.role]
