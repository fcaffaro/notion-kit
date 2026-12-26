import tomllib
from pathlib import Path

from notion_kit.core.version import app_version


def test_version_comes_from_pyproject() -> None:
    """Se fallisce, l'installazione è indietro rispetto a pyproject.toml: `just setup`."""
    text = (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert app_version() == tomllib.loads(text)["project"]["version"]
