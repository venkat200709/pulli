import re
from collections import Counter

import pytest
import yaml

from pulli.library import Control, Library, Unchecked
from tests.conftest import ROOT

PUBLISHED = yaml.safe_load((ROOT / "controls/published.yaml").read_text())
FIXTURES = ROOT / "controls/fixtures"


def everything(library: Library) -> list[Control | Unchecked]:
    return [*library.controls.values(), *library.not_visible, *library.not_covered]


@pytest.mark.parametrize("benchmark", ["cis-aws-7.1.0", "cis-aws-5.0.0"])
def test_every_control_of_the_benchmark_has_a_place(library: Library, benchmark: str) -> None:
    ours = {item.numbers[benchmark] for item in everything(library) if benchmark in item.numbers}
    assert ours == set(PUBLISHED["prowler"]["numbers"][benchmark])


def test_a_control_is_checked_or_not_but_never_both(library: Library) -> None:
    slugs = Counter(item.slug for item in everything(library))
    assert max(slugs.values()) == 1
    checked = {number for item in library.controls.values() for number in item.numbers.items()}
    unchecked = {number for item in (*library.not_visible, *library.not_covered) for number in item.numbers.items()}
    assert checked & unchecked == {("cis-aws-7.1.0", "2.21"), ("cis-aws-7.1.0", "6.1.1"), ("cis-aws-5.0.0", "5.1.1")}


def named_by(source: str, benchmark: str, number: str) -> list[str]:
    lists = PUBLISHED[source]
    return [
        name
        for part in ("numbers", "beside_the_table")
        for name in lists.get(part, {}).get(benchmark, {}).get(number, [])
    ]


def test_every_mapping_agrees_with_the_published_lists(library: Library) -> None:
    for control in library.controls.values():
        for source, names in control.seen_in.items():
            found = {
                name for benchmark, number in control.numbers.items() for name in named_by(source, benchmark, number)
            }
            assert set(names) <= found, control.slug
        security_hub = named_by("security_hub", "cis-aws-5.0.0", control.numbers.get("cis-aws-5.0.0", ""))
        assert sorted(control.seen_in.get("security_hub", ())) == security_hub, control.slug


def test_every_control_has_a_passing_and_a_failing_fixture(library: Library) -> None:
    assert {path.name for path in FIXTURES.iterdir()} == set(library.controls)
    for control in library.controls.values():
        names = {path.name for path in (FIXTURES / control.slug).iterdir()}
        assert control.snippet in names
        assert control.snippet_for_access_logs is None or control.snippet_for_access_logs in names
        assert {name.split("-")[0] for name in names} == {"pass", "fail"}


def test_every_rule_of_ours_belongs_to_one_control(library: Library) -> None:
    rules = {
        f"pulli.{found[1]}"
        for text in library.policies.values()
        if (found := re.match(r"package pulli\.rules\.(\w+)", text))
    }
    used = Counter(check.id for item in library.controls.values() for check in item.checks if check.tool == "opa")
    assert set(used) == rules
    assert max(used.values()) == 1


def test_only_our_own_words_are_kept(library: Library) -> None:
    assert not any(re.match(r"ensure\b", item.title, re.IGNORECASE) for item in everything(library))
