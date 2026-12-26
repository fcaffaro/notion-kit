from datetime import date

import pytest

from notion_kit import NotionKitError
from notion_kit.core.filters import build_filter, build_sorts

SCHEMA = {
    "Titolo": "title",
    "Anno": "number",
    "Stato": "status",
    "Generi": "multi_select",
    "Visto il": "date",
    "Preferito": "checkbox",
    "Codice": "unique_id",
    "Età": "formula",
    "Totale": "rollup",
    "Mappa": "place",
    "a__b": "number",
}


@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("Stato", "Visto", {"status": {"equals": "Visto"}}),
        ("Stato__ne", "Visto", {"status": {"does_not_equal": "Visto"}}),
        ("Stato", None, {"status": {"is_empty": True}}),
        ("Stato__ne", None, {"status": {"is_not_empty": True}}),
        ("Generi", "Horror", {"multi_select": {"contains": "Horror"}}),
        ("Titolo__contains", "al", {"title": {"contains": "al"}}),
        ("Anno__lt", 1980, {"number": {"less_than": 1980}}),
        ("Visto il__gte", date(2026, 1, 5), {"date": {"on_or_after": "2026-01-05"}}),
        ("Visto il__empty", False, {"date": {"is_not_empty": True}}),
        ("Preferito", True, {"checkbox": {"equals": True}}),
        ("Codice", "TASK-42", {"unique_id": {"equals": 42}}),
        ("Età__gt", 3, {"formula": {"number": {"greater_than": 3}}}),
        ("Età", True, {"formula": {"checkbox": {"equals": True}}}),
        ("Totale", 3, {"rollup": {"number": {"equals": 3}}}),
    ],
)
def test_single_condition(key, value, expected) -> None:
    name = key.partition("__")[0]
    assert build_filter(SCHEMA, {key: value}) == {"property": name, **expected}


def test_conditions_are_combined() -> None:
    found = build_filter(SCHEMA, {"Stato": ["A", "B"], "a__b": 1})
    either = [{"property": "Stato", "status": {"equals": value}} for value in "AB"]
    assert found == {"and": [{"or": either}, {"property": "a__b", "number": {"equals": 1}}]}
    assert build_filter(SCHEMA, {}) is None


@pytest.mark.parametrize(
    ("conditions", "message"),
    [
        ({"Ano": 1979}, "Forse «Anno»"),
        ({"Stato__gt": 1}, "si può usare solo eq, ne, empty"),
        ({"Stato": []}, "vuota"),
        ({"Preferito": None}, "non può essere vuota"),
        ({"Preferito": "sì"}, "True o False"),
        ({"Mappa": "x"}, "Non si può filtrare"),
        ({"Totale": "x"}, "non è supportato"),
        ({"Anno__empty": "no"}, "True o False"),
    ],
)
def test_mistakes_are_explained(conditions, message) -> None:
    with pytest.raises(NotionKitError, match=message):
        build_filter(SCHEMA, conditions)


def test_sorts() -> None:
    assert build_sorts(SCHEMA, ["-Anno", "Titolo"]) == [
        {"property": "Anno", "direction": "descending"},
        {"property": "Titolo", "direction": "ascending"},
    ]
    with pytest.raises(NotionKitError):
        build_sorts(SCHEMA, "-Ano")
