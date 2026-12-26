"""`Notion`, `Database` e `Page`: la parte che parla con Notion."""

import os
import re
import warnings
from collections.abc import Iterator, Mapping
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
from notion_client import Client
from notion_client.client import RetryOptions
from notion_client.errors import APIErrorCode, APIResponseError

from notion_kit.core import filters, values
from notion_kit.core.errors import NotionKitError

TOKEN_ENV = "NOTION_TOKEN"
# Dalla 2026-12-01 le query restituiscono solo il titolo, se non si elencano le proprietà volute.
API_VERSION = "2026-03-11"
# Nella 2026-03-11 il Markdown predefinito è ancora quello vecchio, che Notion sta per togliere.
MARKDOWN = {"markdown_version": "v2"}
PAGE_SIZE = 100


class Notion:
    """Punto di partenza. La chiave è `token` o la variabile d'ambiente NOTION_TOKEN."""

    def __init__(self, token: str | None = None, *, http_client: httpx.Client | None = None):
        """`http_client` serve ai test per non usare la rete."""
        token = token or os.environ.get(TOKEN_ENV)
        if not token:
            raise NotionKitError(f"Manca la chiave di Notion: impostala in {TOKEN_ENV}")
        self._client = Client(
            client=http_client,
            auth=token,
            notion_version=API_VERSION,
            retry=RetryOptions(max_retries=5),
        )

    def databases(self) -> list["Database"]:
        """I database condivisi con la connessione."""
        return [Database(self, data) for data in self._search("data_source")]

    def database(self, ref: str) -> "Database":
        """Un database dato il nome, il link o l'ID."""
        ref_id = _parse_id(ref)
        if ref_id:
            return Database(self, self._data_source(ref_id))
        found = [
            data
            for data in self._search("data_source", ref)
            if values.plain_text(data["title"]).casefold() == ref.strip().casefold()
        ]
        if not found:
            raise NotionKitError(
                f"Nessun database «{ref}». Controlla di averlo condiviso con la connessione"
            )
        if len(found) > 1:
            ids = ", ".join(data["id"] for data in found)
            raise NotionKitError(f"Più database si chiamano «{ref}»: usa uno di questi ID: {ids}")
        return Database(self, found[0])

    def page(self, ref: str) -> "Page":
        """Una pagina dato il link o l'ID."""
        ref_id = _parse_id(ref, page=True)
        if not ref_id:
            raise NotionKitError(f"«{ref}» non è il link o l'ID di una pagina")
        return Page(self, self.request("GET", f"pages/{ref_id}"))

    def search(self, title: str) -> list["Page"]:
        """Le pagine con queste parole nel titolo."""
        return [Page(self, data) for data in self._search("page", title)]

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        query: dict[str, Any] | None = None,
    ) -> Any:
        """Una chiamata diretta all'API, per quello che la libreria non copre."""
        return self._client.request(path, method, query=query, body=body)

    def paginate(self, path: str, body: dict[str, Any], limit: int | None = None) -> Iterator[Any]:
        """I risultati di una richiesta POST a pagine."""
        count, cursor = 0, None
        while limit is None or count < limit:
            size = PAGE_SIZE if limit is None else min(PAGE_SIZE, limit - count)
            start = {"start_cursor": cursor} if cursor else {}
            answer = self.request("POST", path, {**body, "page_size": size, **start})
            yield from answer["results"]
            count += len(answer["results"])
            cursor = answer.get("next_cursor")
            if not answer.get("has_more") or not cursor:
                if (answer.get("request_status") or {}).get("type") == "incomplete":
                    raise NotionKitError(
                        "Notion si ferma a 10.000 risultati: restringi la ricerca con un filtro"
                    )
                return

    def _search(self, kind: str, title: str = "") -> Iterator[Any]:
        body: dict[str, Any] = {"filter": {"property": "object", "value": kind}}
        if title:
            body["query"] = title
        return self.paginate("search", body)

    def _data_source(self, ref_id: str) -> Any:
        """Dal 2025 un database contiene una o più "data source": le righe stanno lì."""
        try:
            sources = self.request("GET", f"databases/{ref_id}")["data_sources"]
        except APIResponseError as error:
            if error.code != APIErrorCode.ObjectNotFound:
                raise
            return self.request("GET", f"data_sources/{ref_id}")  # era già l'ID di una data source
        if len(sources) != 1:
            names = ", ".join(f"{source['name']} ({source['id']})" for source in sources)
            raise NotionKitError(f"Il database ha più tabelle, usa l'ID di una: {names or '-'}")
        return self.request("GET", f"data_sources/{sources[0]['id']}")


class Database:
    def __init__(self, notion: Notion, data: dict[str, Any]):
        self._notion = notion
        self.id: str = data["id"]
        self.name = values.plain_text(data["title"])
        # nome → tipo, es. {"Titolo": "title", "Anno": "number"}
        self.properties: dict[str, str] = {
            name: prop["type"] for name, prop in data["properties"].items()
        }

    def __repr__(self) -> str:
        return f"<Database {self.name!r}>"

    def __iter__(self) -> Iterator["Page"]:
        return self._query({}, None)

    def where(
        self,
        conditions: Mapping[str, Any] | None = None,
        /,
        *,
        sort: str | list[str] | None = None,
        limit: int | None = None,
        **more: Any,
    ) -> list["Page"]:
        """Le righe che rispettano tutte le condizioni.

        `where(Stato="Da vedere", Anno__gte=1979, sort="-Anno")`; per i nomi con spazi o uguali a
        `sort` e `limit`, un dizionario: `where({"Visto il__empty": True})`.

        È una lista già completa: così si possono modificare le righe mentre la si scorre, senza che
        quelle uscite dal filtro spostino le pagine di risultati ancora da leggere.
        """
        body: dict[str, Any] = {}
        if found := filters.build_filter(self.properties, {**(conditions or {}), **more}):
            body["filter"] = found
        if sorts := filters.build_sorts(self.properties, sort):
            body["sorts"] = sorts
        return list(self._query(body, limit))

    def first(self, conditions: Mapping[str, Any] | None = None, /, **more: Any) -> "Page | None":
        """La prima riga che rispetta le condizioni, o None."""
        found = self.where(conditions, limit=1, **more)
        return found[0] if found else None

    def add(
        self,
        properties: Mapping[str, Any] | None = None,
        /,
        *,
        icon: str | None = None,
        cover: str | None = None,
        markdown: str | None = None,
        **more: Any,
    ) -> "Page":
        """Una riga nuova: `add(Titolo="Alien", Anno=1979, icon="👽", markdown="# Note")`."""
        body: dict[str, Any] = {
            "parent": {"type": "data_source_id", "data_source_id": self.id},
            "properties": _write(self.properties, {**(properties or {}), **more}),
        }
        if icon:
            body["icon"] = values.image_to_notion(icon, emoji=True)
        if cover:
            body["cover"] = values.image_to_notion(cover, emoji=False)
        if markdown:
            body |= {"markdown": markdown, **MARKDOWN}
        return Page(self._notion, self._notion.request("POST", "pages", body))

    def _query(self, body: dict[str, Any], limit: int | None) -> Iterator["Page"]:
        path = f"data_sources/{self.id}/query"
        for data in self._notion.paginate(path, {**body, "result_type": "page"}, limit):
            yield Page(self._notion, data)


class Page:
    """Una pagina, o la riga di un database. Ogni assegnazione salva subito su Notion."""

    def __init__(self, notion: Notion, data: dict[str, Any]):
        self._notion = notion
        self._load(data)

    def _load(self, data: dict[str, Any]) -> None:
        self._data = data
        self.id: str = data["id"]
        self.url: str = data.get("url", "")
        self.properties: dict[str, str] = {
            name: prop["type"] for name, prop in data["properties"].items()
        }

    def __repr__(self) -> str:
        return f"<Page {self.title!r}>"

    @property
    def title(self) -> str:
        titles = (p for p in self._data["properties"].values() if p["type"] == "title")
        return next((values.to_python(prop) for prop in titles), "")

    def keys(self) -> list[str]:
        """Con questo `dict(pagina)` dà tutti i valori."""
        return list(self.properties)

    def __getitem__(self, name: str) -> Any:
        filters.find_property(self.properties, name)
        prop = self._data["properties"][name]
        if prop.get("has_more"):
            self._complete(prop)
        return values.to_python(prop)

    def __setitem__(self, name: str, value: Any) -> None:
        self.update({name: value})

    def update(self, properties: Mapping[str, Any] | None = None, /, **more: Any) -> None:
        """Più proprietà con una sola richiesta. I testi perdono la formattazione che avevano."""
        changes = _write(self.properties, {**(properties or {}), **more})
        if changes:
            self._patch({"properties": changes})

    @property
    def icon(self) -> str | None:
        """Un'emoji o l'indirizzo di un'immagine; None per toglierla."""
        return values.icon_to_python(self._data.get("icon"))

    @icon.setter
    def icon(self, value: str | None) -> None:
        self._patch({"icon": values.image_to_notion(value, emoji=True)})

    @property
    def cover(self) -> str | None:
        """L'indirizzo di un'immagine; None per toglierla."""
        return values.icon_to_python(self._data.get("cover"))

    @cover.setter
    def cover(self, value: str | None) -> None:
        self._patch({"cover": values.image_to_notion(value, emoji=False)})

    @property
    def markdown(self) -> str:
        """Il contenuto della pagina. Assegnandolo si sostituisce tutto: per aggiungere c'è `append`."""
        answer = self._notion.request("GET", f"pages/{self.id}/markdown", query=MARKDOWN)
        if answer.get("truncated"):
            warnings.warn(
                f"Il testo di «{self.title}» è incompleto: non riscriverlo, perderesti il resto",
                stacklevel=2,
            )
        return answer["markdown"]

    @markdown.setter
    def markdown(self, text: str) -> None:
        # Se nella pagina ci sono sottopagine o database Notion rifiuta, invece di cancellarli
        self._edit_markdown("replace_content", {"new_str": text})

    def append(self, markdown: str) -> None:
        """Aggiunge testo in fondo alla pagina, senza toccare il resto."""
        self._edit_markdown("insert_content", {"content": markdown, "position": {"type": "end"}})

    def trash(self) -> None:
        """Sposta la pagina nel cestino di Notion, da cui si può recuperare."""
        self._patch({"in_trash": True})

    def refresh(self) -> None:
        """Rilegge la pagina, se può essere cambiata nel frattempo."""
        self._load(self._notion.request("GET", f"pages/{self.id}"))

    def _patch(self, body: dict[str, Any]) -> None:
        self._load(self._notion.request("PATCH", f"pages/{self.id}", body))

    def _edit_markdown(self, command: str, body: dict[str, Any]) -> None:
        answer = self._notion.request(
            "PATCH", f"pages/{self.id}/markdown", {"type": command, command: body, **MARKDOWN}
        )
        for warning in answer.get("warnings") or []:
            warnings.warn(f"Notion: {warning.get('message', warning)}", stacklevel=3)

    def _complete(self, prop: dict[str, Any]) -> None:
        """Una relazione arriva con le prime 25 pagine: legge anche le altre."""
        items: list[Any] = []
        query: dict[str, Any] = {"page_size": PAGE_SIZE}
        while True:
            # L'ID arriva già codificato per l'indirizzo
            answer = self._notion.request(
                "GET", f"pages/{self.id}/properties/{prop['id']}", query=query
            )
            items += [item[item["type"]] for item in answer["results"]]
            if not answer.get("has_more"):
                break
            query["start_cursor"] = answer["next_cursor"]
        prop[prop["type"]] = items
        prop["has_more"] = False


def _write(schema: Mapping[str, str], properties: Mapping[str, Any]) -> dict[str, Any]:
    return {
        name: values.to_notion(filters.find_property(schema, name), value)
        for name, value in properties.items()
    }


def _parse_id(ref: str, *, page: bool = False) -> str | None:
    """L'ID in un link di Notion o scritto da solo; None se è un nome.

    Il link di un database ha anche l'ID della vista (`?v=`), quello di una riga aperta di lato ha la
    pagina in `?p=`.
    """
    ref = ref.strip()
    if ref.startswith(("http://", "https://")):
        parts = urlsplit(ref)
        if page and (opened := parse_qs(parts.query).get("p")):
            ref = opened[0]
        else:
            ref = parts.path.rstrip("/").rpartition("/")[2]
        match = re.search(r"([0-9a-f]{32})$", ref.replace("-", ""), re.IGNORECASE)
        if not match:
            raise NotionKitError("Nel link non c'è l'ID di una pagina o di un database")
        return str(UUID(match[1]))
    try:
        return str(UUID(ref))
    except ValueError:
        return None
