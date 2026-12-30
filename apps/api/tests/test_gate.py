import json
import subprocess
from datetime import date
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest
import yaml

from pulli.actions import Stopped
from pulli.exports.sarif import sarif
from pulli.gate.comment import Links, body, headline, summary
from pulli.gate.repository import Repository
from pulli.gate.result import GateResult, Stack
from pulli.gate.rules import read_rules
from pulli.gate.run import annotations, examine, gate
from pulli.library import Library
from pulli.pipeline import Tools
from pulli.seal import Kolam
from pulli.settings import ROOT, Settings
from pulli.verdict import Check, Fault, Verdict
from tests.desk import desk
from tests.fakes import CLOSED, KMS, TLS, block

TODAY = date(2026, 12, 30)
OPEN = "\n".join([block(""), TLS, KMS])
LINKS = Links(repository="https://github.com/shop/infra", commit="abc", run="https://github.com/run")


class Shop:
    def __init__(self, home: Path) -> None:
        self.home = home
        self.git("init", "-q", "-b", "main")
        self.commit({"README.md": "The shop"})

    def git(self, *args: str) -> str:
        names = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
        return subprocess.run(
            ["git", "-C", self.home, *names, *args], check=True, capture_output=True, text=True
        ).stdout

    def commit(self, files: dict[str, str | None]) -> None:
        for name, text in files.items():
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                path.unlink()
            else:
                path.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")


@pytest.fixture
def shop(tmp_path: Path) -> Shop:
    return Shop(tmp_path)


@pytest.fixture
def tools(library: Library, kolam: Kolam) -> Tools:
    return desk(library, kolam)


async def looked(tools: Tools, shop: Shop, base: str | None = "HEAD^", today: date = TODAY) -> GateResult:
    return (await examine(tools, Repository(shop.home), base, today))[0]


def accepted(**more: str) -> str:
    risk = {
        "stack": "infra/logs",
        "control": "s3-block-public-access",
        "resource": "aws_s3_bucket.logs",
        "reason": "The bucket holds the public price list.",
        "owner": "Priya",
        "expires": "2027-01-31",
        **more,
    }
    return json.dumps({"accepted": [risk]})


async def test_only_the_stacks_that_changed_are_checked(tools: Tools, shop: Shop) -> None:
    shop.commit({"infra/logs/main.tf": CLOSED, "infra/old/main.tf": OPEN})
    shop.commit({"infra/logs/more.tf": "# more"})
    result = await looked(tools, shop)
    assert [item.folder for item in result.stacks] == ["infra/logs"]
    assert result.passes
    everything = await looked(tools, shop, None)
    assert [item.folder for item in everything.stacks] == ["infra/logs", "infra/old"]
    assert not everything.passes


async def test_a_change_without_terraform_passes(tools: Tools, shop: Shop) -> None:
    shop.commit({"infra/old/main.tf": OPEN})
    shop.commit({"README.md": "Open every day"})
    result = await looked(tools, shop)
    assert result.passes and result.stacks == ()
    assert "Nothing to check" in headline(result)


async def test_a_removed_stack_is_not_checked_and_a_removed_file_is(tools: Tools, shop: Shop) -> None:
    shop.commit({"a/main.tf": OPEN, "b/main.tf": "\n".join([block(""), KMS, TLS]), "b/access.tf": "# none"})
    shop.commit({"a/main.tf": None, "b/access.tf": None})
    result = await looked(tools, shop)
    assert [item.folder for item in result.stacks] == ["b"]


def calls(home: str) -> str:
    return f'module "files" {{\n  source = "{home}"\n}}\n'


async def test_a_module_that_is_not_there_blocks_and_the_others_are_checked(tools: Tools, shop: Shop) -> None:
    shop.commit({"infra/main.tf": CLOSED})
    shop.commit({"infra/main.tf": OPEN, "net/main.tf": calls("./vpc")})
    result = await looked(tools, shop)
    assert [item.folder for item in result.stacks] == ["infra", "net"] and not result.passes
    assert "no module in vpc" in result.stacks[1].verdict.faults[0].summary


async def test_a_changed_module_checks_every_stack_that_calls_it(tools: Tools, shop: Shop) -> None:
    shop.commit(
        {
            "a/main.tf": calls("../modules/outer"),
            "b/main.tf": calls("../modules/inner"),
            "c/main.tf": CLOSED,
            "modules/outer/main.tf": calls("../inner"),
            "modules/inner/main.tf": CLOSED,
        }
    )
    shop.commit({"modules/inner/main.tf": OPEN})
    result = await looked(tools, shop)
    assert [item.folder for item in result.stacks] == ["a", "b"]
    assert [item.folder for item in (await looked(tools, shop, None)).stacks] == ["a", "b", "c"]


@pytest.mark.parametrize(
    ("files", "checked"),
    [
        ({"m/main.tf": OPEN}, ["m"]),
        ({"m/main.tf": OPEN, "x/main.tf": calls("../m"), ".pulli.yaml": "ignore: [x]"}, ["m"]),
        ({"m/main.tf": OPEN + calls("../n"), "n/main.tf": calls("../m")}, ["m", "n"]),
        ({"m/main.tf": OPEN + calls("./")}, ["m"]),
    ],
)
async def test_a_module_is_never_left_unchecked(
    tools: Tools, shop: Shop, files: dict[str, str | None], checked: list[str]
) -> None:
    shop.commit(files)
    shop.commit({"m/main.tf": f"{files['m/main.tf']}\n# changed"})
    result = await looked(tools, shop)
    assert set(checked) <= {item.folder for item in result.stacks} and not result.passes


def test_the_comment_names_what_it_cannot_check_and_how_to_leave_it_out(library: Library) -> None:
    [opened] = result_of(check("aws_s3_bucket.a")).stacks
    [unread] = result_of(faults=(Fault(summary="Modules are not allowed"),), folder="net").stacks
    result = GateResult(benchmark="cis-aws-7.1.0", stacks=(opened, unread))
    assert headline(result) == "Not ready to merge. 1 of 1 check is open, and Pulli cannot check 1 stack"
    assert '`ignore: ["net"]` in `.pulli.yaml`' in body(library, result, LINKS)
    assert not read_rules('ignore: ["net"]', library).covers("net")


@pytest.mark.parametrize("name", ["evil.tf.json", "terraform.tfvars.json", "main.tofu", "x.auto.tfvars.json"])
async def test_a_file_that_only_terraform_reads_blocks(tools: Tools, shop: Shop, name: str) -> None:
    shop.commit({"infra/main.tf": CLOSED})
    shop.commit({f"infra/{name}": "{}"})
    result = await looked(tools, shop)
    assert not result.passes
    fault = result.stacks[0].verdict.faults[0]
    assert name in fault.summary and fault.place and fault.place.file == name


async def test_a_link_to_another_place_is_never_read(tools: Tools, shop: Shop) -> None:
    (shop.home / "infra").mkdir()
    (shop.home / "infra/main.tf").symlink_to("/etc/passwd")
    shop.git("add", "-A")
    shop.git("commit", "-qm", "link")
    result = await looked(tools, shop)
    assert not result.passes and "link" in result.stacks[0].verdict.faults[0].summary


async def test_what_is_checked_is_the_commit_and_not_the_folder(tools: Tools, shop: Shop) -> None:
    shop.commit({"infra/main.tf": OPEN})
    (shop.home / "infra/main.tf").write_text(CLOSED)
    assert not (await looked(tools, shop)).passes


async def test_an_accepted_risk_lets_it_through_and_stays_visible(tools: Tools, shop: Shop, library: Library) -> None:
    shop.commit({".pulli.yaml": accepted()})
    shop.commit({"infra/logs/main.tf": OPEN})
    result = await looked(tools, shop)
    assert result.passes and result.counted == (4, 0, 1)
    assert not result.stacks[0].verdict.closed
    said = summary(library, result)
    assert "the risk of 1 is accepted" in said and "`Priya` accepted this risk until 2027-01-31" in said


async def test_an_accepted_risk_ends_on_its_last_day(tools: Tools, shop: Shop) -> None:
    shop.commit({".pulli.yaml": accepted(expires="2026-12-30")})
    shop.commit({"infra/logs/main.tf": OPEN})
    assert (await looked(tools, shop)).passes
    assert not (await looked(tools, shop, today=date(2026, 12, 31))).passes


async def test_a_pull_request_cannot_excuse_itself(tools: Tools, shop: Shop) -> None:
    shop.commit({"infra/logs/main.tf": OPEN, ".pulli.yaml": accepted()})
    result = await looked(tools, shop)
    assert not result.passes and result.notes == ("rules_changed",)


async def test_new_rules_alone_pass_when_they_can_be_read(tools: Tools, shop: Shop) -> None:
    shop.commit({".pulli.yaml": accepted()})
    assert (await looked(tools, shop)).passes
    shop.commit({".pulli.yaml": accepted(control="none-such")})
    with pytest.raises(Stopped, match="no such control"):
        await looked(tools, shop)


async def test_the_rules_choose_the_folders(tools: Tools, shop: Shop) -> None:
    shop.commit({".pulli.yaml": "stacks: [infra]\nignore: [infra/examples/*]\nbenchmark: 5.0.0\n"})
    shop.commit({"infra/a/main.tf": OPEN, "infra/examples/x/main.tf": OPEN, "lab/main.tf": OPEN})
    result = await looked(tools, shop)
    assert [item.folder for item in result.stacks] == ["infra/a"] and result.benchmark == "cis-aws-5.0.0"


async def test_a_changed_workflow_is_named(tools: Tools, shop: Shop, library: Library) -> None:
    shop.commit({".github/workflows/pulli.yml": "on: push"})
    result = await looked(tools, shop)
    assert result.notes == ("workflow_changed",) and "changes `.github`" in summary(library, result)


async def test_too_many_stacks_are_refused(tools: Tools, shop: Shop) -> None:
    shop.commit({f"s{number}/main.tf": OPEN for number in range(21)})
    with pytest.raises(Stopped, match="21 stacks changed"):
        await looked(tools, shop)


async def test_a_name_that_looks_like_an_option_is_not_one(tools: Tools, shop: Shop) -> None:
    with pytest.raises(Stopped, match="There is no commit"):
        await looked(tools, shop, "--output=/tmp/x")


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("accepted: [", "not valid YAML"),
        ("a: &x [1]\nb: *x", "not valid YAML"),
        ("everything: allowed", "everything"),
        (accepted(expires="never"), "expires"),
        (accepted(reason="because"), "reason"),
        (accepted(owner=""), "owner"),
        ("benchmark: 1.0.0", "1.0.0"),
        ("x" * 200_000, "larger"),
    ],
)
def test_rules_that_cannot_be_used_are_refused(library: Library, text: str, said: str) -> None:
    with pytest.raises(Stopped, match=said):
        read_rules(text, library)


def result_of(*checks: Check, faults: tuple[Fault, ...] = (), folder: str = "infra") -> GateResult:
    found = Verdict(run="abcd-2345", name=folder, benchmark="cis-aws-7.1.0", checks=checks, faults=faults)
    return GateResult(benchmark="cis-aws-7.1.0", stacks=(Stack(folder=folder, verdict=found),))


def check(resource: str, state: Any = "open") -> Check:
    return Check(
        control="s3-require-tls", title="x", number="0", resource=resource, state=state, when_open="", place=None
    )


HOSTILE = 'aws_s3_bucket.x["`|\n## Ready @everyone <img src=x> ::error::"]'


def test_names_from_the_code_cannot_write_the_comment(library: Library) -> None:
    fault = Fault(summary=HOSTILE, detail=HOSTILE)
    said = body(library, result_of(check(HOSTILE), faults=(fault,), folder=HOSTILE), LINKS)
    bare = [line for line in said.split("\n") if line.startswith(("## ", "::", "<img src=x"))]
    assert bare == []
    for line in said.split("\n"):
        outside = "".join(line.replace("\\|", "").split("`")[::2])
        assert "@everyone" not in outside or line.lstrip().startswith(("- stack", "resource"))


def test_annotations_cannot_start_another_command() -> None:
    lines = annotations(result_of(check(HOSTILE), faults=(Fault(summary=HOSTILE),), folder="a,b\n::x"))
    assert lines and all(line.startswith("::error ") and "\n" not in line for line in lines)


def test_a_long_list_still_fits_one_comment(library: Library) -> None:
    said = body(library, result_of(*(check(f"aws_s3_bucket.{'b' * 150}{at}") for at in range(400))), LINKS)
    assert len(said) < 65_000 and "400 of 400 checks are open" in said


async def test_the_gate_leaves_everything_the_comment_needs(
    library: Library, shop: Shop, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("pulli.gate.run.checking_tools", lambda _: desk(library, Kolam(Settings().kolam_dir)))
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    shop.commit({"infra/logs/main.tf": OPEN})
    out = tmp_path_factory.mktemp("out")
    assert await gate(Settings(), shop.home, "HEAD^", out) is False
    kept = GateResult.model_validate_json((out / "gate.json").read_bytes())
    assert kept.counted == (4, 1, 0)
    assert (out / f"evidence-{kept.stacks[0].verdict.run}.zip").exists()
    uri = json.loads((out / "pulli.sarif").read_text())["runs"][0]["results"][0]["locations"][0]
    assert uri["physicalLocation"]["artifactLocation"]["uri"] == "infra/logs/main.tf"
    assert await gate(Settings(), shop.home, "none", out) is False
    assert "There is no commit none" in (out / "summary.md").read_text()


def test_every_result_for_code_scanning_names_a_file(library: Library) -> None:
    found = result_of(faults=(Fault(summary="Pulli cannot read this"),)).stacks[0].verdict
    for names, wanted in (({"net.tf", "z.tf"}, "infra/net.tf"), ((), "infra/main.tf")):
        told = json.loads(sarif(library, found.benchmark, [("infra", found, names)]))
        [place] = told["runs"][0]["results"][0]["locations"]
        assert place["physicalLocation"]["artifactLocation"]["uri"] == wanted


@pytest.mark.parametrize("name", ["pulli.yml", "pulli-comment.yml"])
def test_the_docs_show_the_workflows_that_are_used(name: str) -> None:
    used = yaml.safe_load((ROOT / "infra/gate/.github/workflows" / name).read_text())
    told = (ROOT / "docs/gate.md").read_text().split(f"`.github/workflows/{name}`")[1]
    shown = yaml.safe_load(dedent(told.split("```yaml\n")[1].split("```")[0]))
    assert shown["permissions"] == used["permissions"]
    assert shown[True].items() <= used[True].items()
    for job, said in shown["jobs"].items():
        assert said.items() <= used["jobs"][job].items()
