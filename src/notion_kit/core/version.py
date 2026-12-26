"""Versione dell'app: sta solo in `pyproject.toml` (la cambia `just release`), qui si legge dai metadati."""

from importlib import metadata


def app_version() -> str:
    try:
        return metadata.version("notion_kit")
    except metadata.PackageNotFoundError:  # sorgente non installato
        return "sconosciuta"
