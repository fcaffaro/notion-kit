"""Da `where(Anno__gte=1979)` ai filtri e all'ordinamento di Notion. Nessuna rete qui."""

import difflib
from collections.abc import Mapping
from datetime import date
from typing import Any

from notion_kit.core.errors import NotionKitError
from notion_kit.core.values import date_text, object_id

_TEXT = {
    "eq": "equals",
    "ne": "does_not_equal",
    "contains": "contains",
    "not_contains": "does_not_contain",
    "startswith": "starts_with",
    "endswith": "ends_with",
}
_NUMBER = {
    "eq": "equals",
    "ne": "does_not_equal",
    "gt": "greater_than",
    "gte": "greater_than_or_equal_to",
    "lt": "less_than",
    "lte": "less_than_or_equal_to",
}
_DATE = {
    "eq": "equals",
    "gt": "after",
    "gte": "on_or_after",
    "lt": "before",
    "lte": "on_or_before",
}
_CHOICE = {"eq": "equals", "ne": "does_not_equal"}
# Per le proprietà con più valori "uguale" vuol dire "contiene"
_LIST = {
    "eq": "contains",
    "ne": "does_not_contain",
    "contains": "contains",
    "not_contains": "does_not_contain",
}

_OPERATORS = {
    **dict.fromkeys(("title", "rich_text", "url", "email", "phone_number", "string"), _TEXT),
    **dict.fromkeys(("number", "unique_id"), _NUMBER),
    **dict.fromkeys(("date", "created_time", "last_edited_time"), _DATE),
    **dict.fromkeys(("select", "status", "checkbox"), _CHOICE),
    **dict.fromkeys(("multi_select", "relation", "people", "created_by", "last_edited_by"), _LIST),
    "files": {},
}
_NAMES = {"empty", *_TEXT, *_NUMBER, *_DATE, *_LIST}
_NEVER_EMPTY = ("checkbox", "unique_id")


def find_property(schema: Mapping[str, str], name: str) -> str:
    """Il tipo della proprietà `name`; se non c'è, un errore che aiuta a trovare quella giusta."""
    if name in schema:
        return schema[name]
    close = difflib.get_close_matches(name, schema, n=1)
    hint = f" Forse «{close[0]}»?" if close else ""
    raise NotionKitError(f"La proprietà «{name}» non c'è.{hint} Ci sono: {', '.join(schema)}")


def build_filter(schema: Mapping[str, str], conditions: Mapping[str, Any]) -> dict[str, Any] | None:
    """Tutte le condizioni devono valere. Una lista di valori vuol dire "uno di questi"."""
    parts = [_condition(schema, key, value) for key, value in conditions.items()]
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else {"and": parts}


def build_sorts(schema: Mapping[str, str], sort: str | list[str] | None) -> list[dict[str, str]]:
    """`"Anno"` crescente, `"-Anno"` decrescente."""
    sorts = []
    for key in [sort] if isinstance(sort, str) else sort or []:
        descending = key not in schema and key.startswith("-")
        name = key[1:] if descending else key
        find_property(schema, name)
        sorts.append({"property": name, "direction": "descending" if descending else "ascending"})
    return sorts


def _condition(schema: Mapping[str, str], key: str, value: Any) -> dict[str, Any]:
    name, operator = key, "eq"
    if key not in schema and "__" in key:
        before, _, after = key.rpartition("__")
        if after in _NAMES:
            name, operator = before, after
    kind = find_property(schema, name)
    if operator == "eq" and isinstance(value, (list, set, frozenset)):
        if not value:
            raise NotionKitError(f"La lista di valori per «{name}» è vuota")
        return {"or": [_single(name, kind, operator, item) for item in value]}
    return _single(name, kind, operator, value)


def _single(name: str, kind: str, operator: str, value: Any) -> dict[str, Any]:
    if value is None and operator in ("eq", "ne"):
        operator, value = "empty", operator == "eq"
    if kind in ("formula", "rollup"):
        inner = _computed_kind(name, kind, operator, value)
        return {"property": name, kind: {inner: _test(name, inner, operator, value)}}
    return {"property": name, kind: _test(name, kind, operator, value)}


def _test(name: str, kind: str, operator: str, value: Any) -> dict[str, Any]:
    if operator == "empty":
        if kind in _NEVER_EMPTY:
            raise NotionKitError(f"«{name}» è di tipo {kind} e non può essere vuota")
        if not isinstance(value, bool):
            raise NotionKitError("Con __empty il valore deve essere True o False")
        return {"is_empty" if value else "is_not_empty": True}
    operators = _OPERATORS.get(kind)
    if operators is None:
        raise NotionKitError(f"Non si può filtrare per «{name}», di tipo {kind}")
    if operator not in operators:
        allowed = ", ".join([*operators, "empty"])
        raise NotionKitError(f"«{name}» è di tipo {kind}: si può usare solo {allowed}")
    return {operators[operator]: _operand(kind, value)}


def _operand(kind: str, value: Any) -> Any:
    if kind in ("date", "created_time", "last_edited_time"):
        return date_text(value)
    if kind in ("relation", "people", "created_by", "last_edited_by"):
        return object_id(value)
    if kind == "unique_id" and isinstance(value, str):
        return int(value.rpartition("-")[2])  # "TASK-42" → 42
    if kind == "checkbox" and not isinstance(value, bool):
        raise NotionKitError(f"Una casella è True o False, non {value!r}")
    return value


def _computed_kind(name: str, kind: str, operator: str, value: Any) -> str:
    """Formule e rollup non dichiarano il tipo del risultato: si capisce dal valore cercato."""
    if operator != "empty":
        if isinstance(value, bool) and kind == "formula":
            return "checkbox"
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return "number"
        if isinstance(value, date):
            return "date"
        if isinstance(value, str) and kind == "formula":
            return "string"
    raise NotionKitError(f"Questo filtro su «{name}», di tipo {kind}, non è supportato")
