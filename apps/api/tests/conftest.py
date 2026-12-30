from pathlib import Path

import pytest

from pulli.library import Library
from pulli.sandbox import DockerSandbox
from pulli.seal import Kolam
from pulli.stages.retrieve import Index

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="session")
def library() -> Library:
    return Library(ROOT / "controls")


@pytest.fixture(scope="session")
def index(library: Library) -> Index:
    return Index(library)


@pytest.fixture(scope="session")
def kolam() -> Kolam:
    return Kolam(ROOT / "packages/kolam")


@pytest.fixture(scope="session")
def docker() -> DockerSandbox:
    return DockerSandbox("pulli/sandbox:local", 120)


@pytest.fixture
def only_the_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pulli.stages.write.restored", lambda library, state: None)
