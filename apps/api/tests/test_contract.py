import json

from pulli.api.app import create_app
from tests.conftest import ROOT


def test_the_published_contract_matches_the_code() -> None:
    kept = json.loads((ROOT / "apps/api/openapi.json").read_text())
    assert kept == create_app().openapi(), "run: uv run python -m pulli.api.export openapi.json, then pnpm types"
