"""Rilascio locale, dietro `just release X.Y.Z`: versione in pyproject.toml e uv.lock, commit e tag `vX.Y.Z`.

Non fa push né build. Con `--check` controlla soltanto che si possa rilasciare.
"""

import argparse
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["pyproject.toml", "uv.lock"]
BRANCH = "main"


def run(*cmd: str) -> str:
    done = subprocess.run(
        cmd, cwd=ROOT, check=False, capture_output=True, text=True, encoding="utf-8"
    )
    if done.returncode:
        output = done.stderr.strip() or done.stdout.strip()
        raise SystemExit(f"Errore in `{' '.join(cmd)}`:\n{output}")
    return done.stdout.strip()


def parse(version: str) -> tuple[int, ...]:
    if not re.fullmatch(r"(0|[1-9]\d*)(\.(0|[1-9]\d*)){2}", version):
        raise SystemExit(f"Versione non valida: {version!r}. Serve X.Y.Z, es. 1.2.0")
    return tuple(int(n) for n in version.split("."))


def current_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)["project"]["version"]


def preflight(version: str) -> None:
    """Si ferma con un messaggio se qualcosa impedisce il rilascio; non modifica niente."""
    wanted, current = parse(version), current_version()
    # uguale va bene: è il primo rilascio della versione già scritta in pyproject.toml
    if wanted < parse(current):
        raise SystemExit(f"{version} è più vecchia della versione attuale ({current})")
    branch = run("git", "branch", "--show-current")
    if branch != BRANCH:
        raise SystemExit(f"Si rilascia da {BRANCH}, sei su {branch or 'un commit staccato'}")
    if dirty := run("git", "status", "--porcelain"):
        raise SystemExit(f"Ci sono modifiche non committate:\n{dirty}")
    if run("git", "tag", "--list", f"v{version}"):
        raise SystemExit(f"Il tag v{version} esiste già")
    run("git", "ls-files", "--error-unmatch", *FILES)  # uv.lock deve essere nel repo


def release(version: str) -> None:
    preflight(version)
    if version != current_version():
        try:
            run("uv", "version", version, "--no-sync")
            run("git", "commit", "-m", f"Release v{version}", "--", *FILES)
        except SystemExit:
            run("git", "restore", "--staged", "--worktree", "--", *FILES)
            raise
    run("git", "tag", "-a", f"v{version}", "-m", f"v{version}")
    print(f"Creato v{version}. Per pubblicarlo: git push --follow-tags")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("--check", action="store_true", help="controlla soltanto")
    args = parser.parse_args()
    (preflight if args.check else release)(args.version)
