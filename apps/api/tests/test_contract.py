import json

from pulli.api.app import create_app
from pulli.api.pages import pages
from tests.conftest import ROOT

AGAIN = "run: uv run python -m pulli.api.export openapi.json ../../docs/api.md, then pnpm types"


def test_the_published_contract_matches_the_code() -> None:
    kept = json.loads((ROOT / "apps/api/openapi.json").read_text())
    assert kept == create_app().openapi(), AGAIN


def test_the_pages_about_the_api_match_the_code() -> None:
    assert (ROOT / "docs/api.md").read_text() == pages(create_app()), AGAIN
