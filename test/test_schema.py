"""Keep the sample profile and the published schema in step."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
jsonschema = pytest.importorskip("jsonschema")


def test_sample_matches_schema() -> None:
    schema = json.loads((ROOT / "kindling_core" / "assets" / "deploy.schema.json").read_text())
    profile = json.loads((ROOT / "kindling_core" / "assets" / "deploy.json").read_text())
    jsonschema.validate(profile, schema)
