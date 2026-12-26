# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

`AGENTS.md` (imported above) is the primary instruction file. Everything above its "## Project notes" heading comes from the copier template: do not edit it here. Project-specific facts go under "Project notes" or in this file, which belongs to the project (`copier update` never overwrites it).

## Fatti del progetto
- È una libreria: del template sono stati tolti `demo.py`, `core/paths.py` e le ricette `dev` e `dev-demo`, anche se `AGENTS.md` li cita. Non ripristinarli con `copier update`.
- `API_VERSION` è `2026-03-11` di proposito: dalla `2026-12-01` query e ricerca restituiscono solo il titolo, se non si passa `filter_properties`. Guida: https://developers.notion.com/guides/get-started/upgrade-guide-2026-12-01.md
- Le chiamate passano da `Notion.request`: alcuni metodi di `notion-client` scartano parametri nuovi come `markdown_version`.
- `where()` legge tutto prima di restituire: modificare le righe durante una lettura a pagine potrebbe farne saltare alcune.
- La chiave vera sta solo in `.env`; i test la tolgono dall'ambiente. Non provare scritture su un Notion vero senza chiedere.
