"""Conversione tra le proprietà di Notion e i valori Python. Nessuna rete qui."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, NamedTuple

from notion_kit.core.errors import NotionKitError

TEXT_TYPES = ("title", "rich_text")
PLAIN_TYPES = ("number", "checkbox", "url", "email", "phone_number")
# Il limite è 2000 per pezzo; 1000 basta anche se Notion conta doppio le emoji
TEXT_CHUNK = 1000


class DateRange(NamedTuple):
    start: date | datetime
    end: date | datetime


@dataclass(frozen=True)
class Person:
    id: str
    name: str | None = None

    def __str__(self) -> str:
        return self.name or self.id


@dataclass(frozen=True)
class File:
    name: str
    url: str
    # Caricato su Notion: l'indirizzo scade dopo poco
    hosted: bool = False


def plain_text(rich_text: list[dict[str, Any]]) -> str:
    return "".join(part.get("plain_text", "") for part in rich_text)


def to_python(prop: dict[str, Any]) -> Any:
    """Il valore di una proprietà letta da Notion. Le celle vuote sono None, "" o []."""
    kind = prop["type"]
    value = prop.get(kind)
    if kind in PLAIN_TYPES:
        return value
    if kind in TEXT_TYPES:
        return plain_text(value or [])
    if kind in ("select", "status"):
        return value["name"] if value else None
    if kind == "multi_select":
        return [option["name"] for option in value or []]
    if kind == "date":
        return _read_date(value)
    if kind in ("created_time", "last_edited_time"):
        return _parse_date(value) if value else None
    if kind in ("created_by", "last_edited_by"):
        return _read_person(value) if value else None
    if kind == "people":
        return [_read_person(person) for person in value or []]
    if kind == "relation":
        return [page["id"] for page in value or []]
    if kind == "files":
        return [_read_file(file) for file in value or []]
    if kind == "unique_id":
        return _read_unique_id(value)
    if kind in ("formula", "rollup"):
        return _read_computed(kind, value)
    if kind == "verification":
        return value["state"] if value else None
    return value  # place, button e tipi futuri: il dato di Notion così com'è


def _read_computed(kind: str, value: Any) -> Any:
    result = value["type"]
    if result == "unsupported":
        raise NotionKitError(f"Notion non riesce a calcolare questa proprietà ({kind})")
    if result == "array":
        return [to_python(item) for item in value["array"]]
    return _read_date(value["date"]) if result == "date" else value[result]


def _read_unique_id(value: Any) -> str | int | None:
    if not value or value["number"] is None:
        return None
    return f"{value['prefix']}-{value['number']}" if value.get("prefix") else value["number"]


def _read_person(value: dict[str, Any]) -> Person:
    return Person(value["id"], value.get("name"))


def _read_file(value: dict[str, Any]) -> File:
    hosted = value.get("type") == "file"
    return File(value["name"], value["file" if hosted else "external"]["url"], hosted)


def _read_date(value: Any) -> date | datetime | DateRange | None:
    if not value:
        return None
    start = _parse_date(value["start"])
    return DateRange(start, _parse_date(value["end"])) if value.get("end") else start


def _parse_date(text: str) -> date | datetime:
    return datetime.fromisoformat(text) if "T" in text else date.fromisoformat(text)


def to_notion(kind: str, value: Any) -> dict[str, Any]:
    """Il contrario di `to_python`, per scrivere una proprietà di tipo `kind`. None la svuota."""
    if kind in TEXT_TYPES:
        text = "" if value is None else _expect(kind, value, str)
        chunks = (text[i : i + TEXT_CHUNK] for i in range(0, len(text), TEXT_CHUNK))
        return {kind: [{"type": "text", "text": {"content": chunk}} for chunk in chunks]}
    if kind == "number":
        if isinstance(value, bool):
            raise _wrong_type(kind, value)
        return {kind: None if value is None else _expect(kind, value, int, float)}
    if kind == "checkbox":
        return {kind: _expect(kind, value, bool)}
    if kind in ("url", "email", "phone_number"):
        return {kind: _expect(kind, value, str) if value else None}
    if kind in ("select", "status"):
        return {kind: {"name": _expect(kind, value, str)} if value else None}
    if kind == "multi_select":
        return {kind: [{"name": _expect(kind, name, str)} for name in _items(kind, value)]}
    if kind == "date":
        return {kind: _write_date(value)}
    if kind in ("people", "relation"):
        return {kind: [{"id": object_id(item)} for item in _items(kind, value)]}
    if kind == "files":
        return {kind: [_write_file(item) for item in _items(kind, value)]}
    raise NotionKitError(f"Le proprietà di tipo {kind} non si possono scrivere")


def object_id(value: Any) -> str:
    """L'ID di una pagina o di una persona, dato l'oggetto o direttamente l'ID."""
    found = value if isinstance(value, str) else getattr(value, "id", None)
    if not isinstance(found, str):
        raise NotionKitError(f"Serve una pagina, una persona o un ID, non {value!r}")
    return found


def date_text(value: Any) -> str:
    """Data in formato ISO. Un orario senza fuso è inteso nel fuso del computer (per Notion sarebbe UTC)."""
    if isinstance(value, datetime):
        return (value.astimezone() if value.tzinfo is None else value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return _expect("date", value, str)


def _write_date(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    if isinstance(value, tuple):
        start, end = value
        return {"start": date_text(start), "end": date_text(end)}
    return {"start": date_text(value)}


def _write_file(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        value = File(value.rstrip("/").rsplit("/", 1)[-1][:100] or value[:100], value)
    if not isinstance(value, File):
        raise _wrong_type("files", value)
    if value.hosted:
        raise NotionKitError(
            f"«{value.name}» è caricato su Notion e il suo indirizzo scade: riscrivendolo si perderebbe"
        )
    return {"name": value.name, "type": "external", "external": {"url": value.url}}


def _items(kind: str, value: Any) -> Iterable[Any]:
    if value is None:
        return []
    # Una stringa si può scorrere: senza questo controllo "Rosso" diventerebbe R, o, s, s, o
    if isinstance(value, str) or not isinstance(value, Iterable):
        raise NotionKitError(f"Una proprietà {kind} vuole una lista, non {value!r}")
    return value


def _expect(kind: str, value: Any, *types: type) -> Any:
    if not isinstance(value, types):
        raise _wrong_type(kind, value)
    return value


def _wrong_type(kind: str, value: Any) -> NotionKitError:
    return NotionKitError(f"{value!r} non è un valore adatto a una proprietà {kind}")


def icon_to_python(icon: dict[str, Any] | None) -> str | None:
    """L'emoji, oppure l'indirizzo dell'immagine."""
    if not icon:
        return None
    value = icon[icon["type"]]
    return value if isinstance(value, str) else value.get("url") or value.get("name")


def image_to_notion(value: str | None, *, emoji: bool) -> dict[str, Any] | None:
    """Icona o copertina: un indirizzo web o, solo per l'icona, un'emoji."""
    if value is None:
        return None
    if value.startswith(("http://", "https://")):
        return {"type": "external", "external": {"url": value}}
    if emoji:
        return {"type": "emoji", "emoji": value}
    raise NotionKitError("La copertina deve essere un indirizzo web")
