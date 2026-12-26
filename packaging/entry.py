"""Entry point per PyInstaller (evita problemi con gli import relativi di __main__)."""

from notion_kit.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
