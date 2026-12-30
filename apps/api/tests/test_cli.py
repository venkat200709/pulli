import json
from pathlib import Path
from typing import Any

import pytest

from pulli import cli
from pulli.library import Library
from pulli.seal import Kolam
from tests.desk import desk, with_answers
from tests.fakes import CLOSED, READING, fenced
from tests.test_actions import NEAR, OPEN


@pytest.fixture
def shop(tmp_path: Path) -> Path:
    for file in OPEN:
        (tmp_path / file.name).write_text(file.text)
    return tmp_path


@pytest.fixture
def answers(library: Library, kolam: Kolam, monkeypatch: pytest.MonkeyPatch) -> Any:
    def give(*said: str) -> None:
        given = with_answers(desk(library, kolam), *said)
        monkeypatch.setattr("pulli.assembly.tools", lambda _: given)

    monkeypatch.setattr("pulli.local.checking_tools", lambda _: desk(library, kolam))
    return give


@pytest.mark.usefixtures("answers")
def test_the_exit_code_tells_a_script_how_it_went(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["check", str(shop)]) == 1
    assert "1 of 4 checks is open" in capsys.readouterr().out
    for file in OPEN:
        (shop / file.name).unlink()
    assert cli.main(["check", str(shop)]) == 2
    assert capsys.readouterr().out == ""
    (shop / "main.tf").write_text(CLOSED)
    assert cli.main(["check", str(shop)]) == 0
    assert cli.main(["check", str(shop / "nowhere")]) == 2
    assert cli.main(["check", str(shop), "--output", str(shop / "nowhere/report.pdf")]) == 2


@pytest.mark.usefixtures("answers")
def test_the_name_of_the_output_decides_its_form(shop: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for name, start in (("a.pdf", b"%PDF-"), ("a.zip", b"PK"), ("a.sarif", b"{"), ("a.json", b"{"), ("a.txt", b"1 of")):
        assert cli.main(["check", str(shop), "--output", str(shop / name)]) == 1
        assert (shop / name).read_bytes().startswith(start)
    capsys.readouterr()
    assert cli.main(["check", str(shop), "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)["verdict"]["passes"] is False


def test_a_fix_can_be_shown_before_it_is_written(shop: Path, answers: Any, capsys: pytest.CaptureFixture[str]) -> None:
    before = (shop / "main.tf").read_text()
    answers(fenced(NEAR))
    assert cli.main(["fix", str(shop), "--show"]) == 0
    shown = capsys.readouterr().out
    assert '+resource "aws_s3_bucket_public_access_block"' in shown and "\n-" not in shown.replace("\n--- ", "")
    assert (shop / "main.tf").read_text() == before
    answers(fenced(NEAR))
    assert cli.main(["fix", str(shop)]) == 0
    assert "public_access_block" in (shop / "main.tf").read_text()
    assert (shop / "more.tf").read_text() == OPEN[1].text


@pytest.mark.usefixtures("answers")
def test_a_folder_that_is_locked_is_refused_before_the_model_works(
    shop: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("os.access", lambda *_: False)
    for command in (["fix", str(shop)], ["gen", "A private bucket", "--to", str(shop / "new/one")]):
        assert cli.main(command) == 2
        assert "may not write to" in capsys.readouterr().err


def test_a_new_stack_goes_into_an_empty_folder(shop: Path, answers: Any, capsys: pytest.CaptureFixture[str]) -> None:
    answers(json.dumps(READING), fenced(CLOSED))
    assert cli.main(["gen", "A bucket for app logs", "--to", str(shop)]) == 2
    assert "Name an empty folder" in capsys.readouterr().err
    assert cli.main(["gen", "A bucket for app logs", "--to", str(shop / "new/logs")]) == 0
    assert (shop / "new/logs/main.tf").exists()
    answers(json.dumps({**READING, "readers": "everyone"}))
    assert cli.main(["gen", "A bucket for app logs", "--to", str(shop / "asked")]) == 3
    assert "--answer" in capsys.readouterr().err and not (shop / "asked").exists()
