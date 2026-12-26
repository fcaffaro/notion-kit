# Notion Kit

Libreria per usare Notion da Python con valori normali: database, pagine e testi

<!-- Everything above "## Project notes" comes from the project template (copier).
     Change it in the template repo, not here. Add project-specific facts below. -->

## Stack
Python 3.12+, managed with uv. Task runner: just.
Library only (no UI): everything lives in `core/`.

## Commands
Always use these instead of calling pip, pytest or ruff directly.
The justfile works from both WSL and PowerShell. On Windows the venv lives in `%LOCALAPPDATA%\notion_kit\.venv`, so it never replaces the WSL one in `.venv/` (`UV_PROJECT_ENVIRONMENT` at the top of the justfile).
- `just setup` install dependencies
- `just dev` run the app in development, on its own data in `.local-data/`
- `just run` run it like the installed app, on the user's REAL data: do not use it to try changes, a migration in progress would reach the real database
- `just dev-demo` run it on made-up data in `.dev-data/` (`--reset` rebuilds it; other arguments go to the app)
- `just test` run the tests (arguments go to pytest: `just test -k name`, `just test tests/test_core.py::test_x`)
- `just check` lint + format check + type check (pyright, basic) + tests
- `just fmt` auto-format
- `just release X.Y.Z` bump the version, commit and tag (no push, no build). Only when asked

## Architecture
- `src/notion_kit/core/`: domain logic and services. Pure Python. Keep it free of UI and I/O frameworks.
- User data never goes in the repo: use `core/paths.py` (platformdirs). `NOTION_KIT_DATA_DIR` points the whole app at another folder (demo data, manual tests; `.dev-data/` and `.local-data/` are git-ignored).
- The version lives only in `pyproject.toml` and changes only through `just release`; code reads it with `core/version.py`.
- Entry point is `python -m notion_kit`; `packaging/entry.py` exists only for PyInstaller.
- `src/notion_kit/demo.py` sets the data dir to `.dev-data/`, calls `seed()` when it is empty, then starts the app. Keep `seed()` in step with the domain: it is how the app gets looked at by hand.

## Testing
- Tests live in `tests/`, one `test_<module>.py` per module, run with `just test`.
- New or changed behaviour in `core/` ships with tests in the same change. For a bug fix, first write a test that fails because of the bug, then fix it.
- Test logic directly in `core/`, not through the UI or API layer.
- `tests/conftest.py` points the data dir at `tmp_path` for every test.
- Tests must be deterministic and offline: no network, no real LLM or external API calls, no unseeded randomness, no dependence on the clock.
- Isolate the filesystem: the data dir is already `tmp_path` (autouse fixture); never touch the real user data directory.
- Mock only at the boundaries (network, external services, model inference). Never mock the code under test.
- Keep tests fast. For model-heavy code use tiny fixtures or stubs.
- Never make a test pass by weakening it: do not delete, skip, xfail or loosen assertions without telling me why. If you think a test is wrong, say so and explain.

## Definition of done
- `just check` passes.
- README sections "Stato" and "Prossimo passo" are updated if the task changed them.

## Do not
- Add dependencies without asking.
- Edit `.copier-answers.yml` or the template-managed sections of this file.
- Commit `build/`, `dist/`, `data/`, `.dev-data/`, `.local-data/` or `.env`. Do commit `uv.lock`: `just release` needs it.

## Project notes
<!-- Project-specific facts only: domain concepts, gotchas, external services, env quirks.
     Do not repeat the commands or rules above. -->
