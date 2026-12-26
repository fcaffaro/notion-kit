# Notion Kit

Libreria per usare Notion da Python con valori normali: database, pagine e testi

## Stato
- **Target:** libreria, da usare in altri progetti Python
- **Stack:** Python 3.12+ · [`notion-client`](https://pypi.org/project/notion-client/) per le chiamate di base
- **Perché questo stack:** `notion-client` gestisce chiamate ed errori; qui c'è solo la parte che semplifica. Se servono molte più funzioni, c'è [`ultimate-notion`](https://pypi.org/project/ultimate-notion/).
- **Prossimo passo:** prova con un Notion vero, su un database di prova. Finora solo test con un Notion finto.

## Per iniziare
1. Crea una connessione su https://app.notion.com/developers e copia la chiave in `.env` (vedi `.env.example`) o nella variabile `NOTION_TOKEN`.
2. In Notion condividi con la connessione i database da usare: vede solo quelli.
3. `just run` elenca i database visibili, `just run Film` le proprietà di uno.

In un altro progetto: `uv add --editable ../notion-kit`. Il file `.env` lo legge solo `just`: lì va impostata la variabile.

## Uso
```python
from datetime import date

from notion_kit import Notion

notion = Notion()
film = notion.database("Film")  # nome, link o ID

for f in film.where(Stato="Da vedere", Anno__gte=1979, sort="-Anno"):
    print(f["Titolo"], f["Generi"])  # valori Python normali
    f["Stato"] = "Visto"  # salva subito
    f.icon = "🎬"

nuovo = film.add(Titolo="Alien", Anno=1979, markdown="# Appunti")
nuovo.update({"Visto il": date.today()}, Stato="Visto")  # più valori, una richiesta
nuovo.append("Altro testo in fondo")
print(nuovo.markdown)
```

| Cosa | Come |
|---|---|
| Tutte le righe | `for riga in film` |
| Filtri | `Anno=1979`, `Anno__gte=1979`, `Stato=["A", "B"]` (uno dei due), `Stato=None` (vuoto) |
| Operatori | `ne` `gt` `gte` `lt` `lte` `contains` `not_contains` `startswith` `endswith` `empty` |
| Nomi con spazi | `film.where({"Visto il__empty": True})` |
| Una sola riga | `film.first(Titolo="Alien")`, `None` se non c'è |
| Tutti i valori di una riga | `dict(riga)` |
| Pagine | `notion.page(link)`, `notion.search("parole del titolo")` |
| Copertina, cestino, rilettura | `pagina.cover = "https://…"`, `pagina.trash()`, `pagina.refresh()` |
| Tutto il resto dell'API | `notion.request("GET", "users/me")` |

## Da sapere
- Assegnare un testo o `markdown` **sostituisce** quello che c'era, formattazione compresa. Per aggiungere c'è `append`.
- `select` e `multi_select` creano da soli le opzioni che non esistono: attenzione agli errori di battitura. `status` invece dà errore.
- Relazioni e persone si leggono come ID e oggetti `Person`; si scrivono con una pagina, una persona o un ID.
- I file caricati su Notion si leggono ma non si riscrivono, perché il loro indirizzo scade.
- Un orario senza fuso è inteso in quello del computer.
- Una query si ferma a 10.000 righe (limite di Notion): la libreria dà errore invece di restituirne solo una parte.

## Comandi (`just` per la lista completa)
| Comando | Cosa fa |
|---|---|
| `just setup` | installa dipendenze (uv) |
| `just run [nome]` | elenca i database, o le proprietà di uno (legge soltanto) |
| `just test` / `just check` | test / lint + tipi + test |
| `just release 1.2.0` | da `main`: `check`, versione, commit e tag (niente push né build) |

## Struttura
- `src/notion_kit/core/client.py` `Notion`, `Database`, `Page`: l'unico file che usa la rete
- `src/notion_kit/core/values.py` proprietà di Notion ↔ valori Python · `filters.py` filtri e ordinamento
- `tests/conftest.py` il Notion finto dei test

Da Windows il venv è in `%LOCALAPPDATA%\notion_kit\.venv`, così non sostituisce quello di WSL in `.venv/`.
