# Comandi standard di Notion Kit - stessi in ogni progetto: `just` per la lista.
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set dotenv-load := true

# Da PowerShell il venv sta fuori dal repo: quello in .venv/ resta di WSL (i due non sono compatibili)
export UV_PROJECT_ENVIRONMENT := if os_family() == "windows" { env("LOCALAPPDATA") / "notion_kit" / ".venv" } else { justfile_directory() / ".venv" }

app_name := "NotionKit"
icon     := ""   # override: just icon=assets/app.ico build

default:
    @just --list

# Crea/aggiorna il virtualenv con tutte le dipendenze (incluso dev)
setup:
    uv sync

# Database visibili con la chiave in .env; con un nome, le sue proprietà: `just run Film` (legge soltanto)
run *args:
    uv run python -m notion_kit {{args}}

# Esegue i test
test *args:
    uv run pytest {{args}}

# Lint + format check
lint:
    uv run ruff check .
    uv run ruff format --check .

# Controllo dei tipi (pyright, modalità basic)
typecheck:
    uv run pyright

# Formatta il codice
fmt:
    uv run ruff check --fix .
    uv run ruff format .

# Lint + tipi + test, da lanciare prima di un commit/build
check: lint typecheck test

# Rilascia una versione da main, dopo `check`: pyproject.toml, commit e tag vX.Y.Z (niente push né build)
release version: (_release-check version) check
    uv run python scripts/release.py {{version}}

_release-check version:
    uv run python scripts/release.py --check {{version}}

# Pulisce gli artefatti di build
clean:
    uv run python -c "import shutil; [shutil.rmtree(p, ignore_errors=True) for p in ('build', 'dist', '.pytest_cache', '.ruff_cache')]"
