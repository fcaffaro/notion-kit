import json
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

from notion_kit import Notion
from notion_kit.core.client import TOKEN_ENV

DB_ID = "11111111-1111-1111-1111-111111111111"
SOURCE_ID = "22222222-2222-2222-2222-222222222222"
SCHEMA = {
    "Titolo": "title",
    "Anno": "number",
    "Stato": "status",
    "Generi": "multi_select",
    "Visto il": "date",
    "Attori": "relation",
    "Durata": "formula",
}


def text(content: str) -> list[dict[str, Any]]:
    return [{"type": "text", "plain_text": content, "text": {"content": content}}]


def row(number: int, title: str, **changes: Any) -> dict[str, Any]:
    """Una riga come la restituisce Notion."""
    empty: dict[str, Any] = {
        "Titolo": text(title),
        "Anno": None,
        "Stato": None,
        "Generi": [],
        "Visto il": None,
        "Attori": [],
        "Durata": {"type": "number", "number": None},
    }
    properties = {
        name: {"id": f"p{i}", "type": kind, kind: changes.get(name, empty[name])}
        for i, (name, kind) in enumerate(SCHEMA.items())
    }
    return {
        "object": "page",
        "id": f"00000000-0000-0000-0000-{number:012d}",
        "url": f"https://www.notion.so/{number:032d}",
        "icon": None,
        "cover": None,
        "properties": properties,
    }


class FakeNotion:
    """Il minimo di Notion che serve ai test: niente rete e tutte le richieste registrate."""

    def __init__(self) -> None:
        self.rows = {r["id"]: r for r in (row(1, "Alien", Anno=1979), row(2, "Blade Runner"))}
        self.sources = [self.source(SOURCE_ID, "Film")]
        self.markdown = "# Note"
        self.requests: list[tuple[str, str, Any, dict[str, list[str]]]] = []
        self.headers = httpx.Headers()
        self.answers: list[httpx.Response] = []  # da dare prima di quelle normali

    @staticmethod
    def source(source_id: str, name: str) -> dict[str, Any]:
        properties = {n: {"id": n, "name": n, "type": k, k: {}} for n, k in SCHEMA.items()}
        return {
            "object": "data_source",
            "id": source_id,
            "title": text(name),
            "properties": properties,
        }

    def sent(self, method: str) -> list[Any]:
        return [body for sent_method, _, body, _ in self.requests if sent_method == method]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        path = request.url.raw_path.decode().partition("?")[0].removeprefix("/v1/")
        self.requests.append((request.method, path, body, parse_qs(request.url.query.decode())))
        self.headers = request.headers
        if self.answers:
            return self.answers.pop(0)
        answer = self.answer(request.method, path, body)
        return httpx.Response(200, json=answer) if answer is not None else not_found()

    def answer(self, method: str, path: str, body: Any) -> Any:
        match method, path.split("/"):
            case "POST", ["search"]:
                pages = body["filter"]["value"] == "page"
                return self.chunk(list(self.rows.values()) if pages else self.sources, body)
            case "GET", ["databases", db_id] if db_id == DB_ID:
                sources = [
                    {"id": s["id"], "name": s["title"][0]["plain_text"]} for s in self.sources
                ]
                return {"object": "database", "id": DB_ID, "data_sources": sources}
            case "GET", ["data_sources", source_id]:
                return next((s for s in self.sources if s["id"] == source_id), None)
            case "POST", ["data_sources", _, "query"]:
                return self.chunk(list(self.rows.values()), body)
            case "POST", ["pages"]:
                page = row(len(self.rows) + 1, "")
                self.rows[page["id"]] = page
                return self.change(page, body)
            case "GET", ["pages", page_id]:
                return self.rows.get(page_id)
            case "PATCH", ["pages", page_id]:
                return self.change(self.rows[page_id], body)
            case _, ["pages", _, "markdown"]:
                return {"object": "page_markdown", "markdown": self.markdown, "truncated": False}
        return None

    @staticmethod
    def chunk(items: list[Any], body: Any) -> dict[str, Any]:
        start = int(body.get("start_cursor", 0))
        end = start + body["page_size"]
        more = end < len(items)
        return {
            "results": items[start:end],
            "has_more": more,
            "next_cursor": str(end) if more else None,
        }

    @staticmethod
    def change(page: dict[str, Any], body: Any) -> dict[str, Any]:
        for name, value in body.get("properties", {}).items():
            for part in value.get("title", []):
                part["plain_text"] = part["text"]["content"]
            page["properties"][name].update(value)
        page.update({key: body[key] for key in ("icon", "cover", "in_trash") if key in body})
        return page


def not_found() -> httpx.Response:
    error = {"object": "error", "status": 404, "code": "object_not_found", "message": "Non c'è"}
    return httpx.Response(404, json=error)


@pytest.fixture(autouse=True)
def no_real_token(monkeypatch):
    """Nessun test può usare la chiave vera."""
    monkeypatch.delenv(TOKEN_ENV, raising=False)


@pytest.fixture
def fake() -> FakeNotion:
    return FakeNotion()


@pytest.fixture
def notion(fake) -> Notion:
    return Notion("chiave", http_client=httpx.Client(transport=httpx.MockTransport(fake)))


@pytest.fixture
def film(notion):
    return notion.database("Film")
