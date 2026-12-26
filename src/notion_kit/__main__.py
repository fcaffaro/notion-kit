"""`python -m notion_kit`: i database che la connessione vede. Con un nome o un link, le sue proprietà.

Legge soltanto: serve a controllare che la chiave funzioni e a vedere i nomi da usare nel codice.
"""

import sys

from notion_client.errors import APIResponseError

from notion_kit import Notion, NotionKitError


def main(argv: list[str] | None = None, notion: Notion | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        notion = notion or Notion()
        if args:
            for name, kind in notion.database(" ".join(args)).properties.items():
                print(f"{name}: {kind}")
        else:
            databases = notion.databases()
            for database in databases:
                print(f"{database.name} ({database.id})")
            if not databases:
                print("Nessun database condiviso con questa connessione")
    except (NotionKitError, APIResponseError) as error:
        print(f"Errore: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
