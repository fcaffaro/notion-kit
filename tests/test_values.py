from datetime import UTC, date, datetime

import pytest

from notion_kit import DateRange, File, NotionKitError, Person
from notion_kit.core.values import icon_to_python, to_notion, to_python

DAY = date(2026, 1, 5)
MOMENT = datetime(2026, 1, 5, 9, 30, tzinfo=UTC)


def read(kind, value):
    return to_python({"id": "x", "type": kind, kind: value})


@pytest.mark.parametrize(
    ("kind", "raw", "expected"),
    [
        ("title", [{"plain_text": "Al"}, {"plain_text": "ien"}], "Alien"),
        ("rich_text", [], ""),
        ("number", 7.5, 7.5),
        ("checkbox", False, False),
        ("select", {"name": "Horror"}, "Horror"),
        ("status", None, None),
        ("multi_select", [{"name": "a"}, {"name": "b"}], ["a", "b"]),
        ("date", {"start": "2026-01-05", "end": None}, DAY),
        ("date", {"start": "2026-01-05", "end": "2026-01-06"}, DateRange(DAY, date(2026, 1, 6))),
        ("created_time", "2026-01-05T09:30:00.000Z", MOMENT),
        ("people", [{"object": "user", "id": "u"}], [Person("u")]),
        ("relation", [{"id": "p"}], ["p"]),
        ("unique_id", {"prefix": "TASK", "number": 42}, "TASK-42"),
        ("unique_id", {"prefix": None, "number": 42}, 42),
        ("formula", {"type": "boolean", "boolean": True}, True),
        ("formula", {"type": "date", "date": {"start": "2026-01-05"}}, DAY),
        ("rollup", {"type": "array", "array": [{"type": "number", "number": 8}]}, [8]),
    ],
)
def test_reading(kind, raw, expected) -> None:
    assert read(kind, raw) == expected


def test_files() -> None:
    raw = [
        {"name": "a", "type": "external", "external": {"url": "https://e.com/a"}},
        {"name": "b", "type": "file", "file": {"url": "https://s3/b", "expiry_time": "x"}},
    ]
    outside, uploaded = read("files", raw)
    assert (outside, uploaded.hosted) == (File("a", "https://e.com/a"), True)
    assert to_notion("files", [outside, "https://e.com/c.pdf"])["files"][1]["name"] == "c.pdf"
    with pytest.raises(NotionKitError, match="scade"):
        to_notion("files", [uploaded])


def test_values_notion_cannot_compute_are_an_error() -> None:
    with pytest.raises(NotionKitError, match="calcolare"):
        read("rollup", {"type": "unsupported", "unsupported": {}})


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("number", 0, 0),
        ("number", None, None),
        ("checkbox", True, True),
        ("url", "", None),
        ("select", "Horror", {"name": "Horror"}),
        ("status", None, None),
        ("multi_select", ["a"], [{"name": "a"}]),
        ("multi_select", None, []),
        ("date", DAY, {"start": "2026-01-05"}),
        ("date", MOMENT, {"start": "2026-01-05T09:30:00+00:00"}),
        ("date", DateRange(DAY, DAY), {"start": "2026-01-05", "end": "2026-01-05"}),
        ("people", [Person("u", "Ada")], [{"id": "u"}]),
        ("relation", ["p"], [{"id": "p"}]),
        ("title", None, []),
    ],
)
def test_writing(kind, value, expected) -> None:
    assert to_notion(kind, value) == {kind: expected}


def test_times_without_a_zone_get_the_local_one() -> None:
    start = to_notion("date", datetime(2026, 1, 5, 9, 30))["date"]["start"]
    assert datetime.fromisoformat(start) == datetime(2026, 1, 5, 9, 30).astimezone()


def test_long_texts_are_split() -> None:
    parts = to_notion("rich_text", "x" * 2500)["rich_text"]
    assert [len(part["text"]["content"]) for part in parts] == [1000, 1000, 500]


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("number", "1979"),
        ("number", True),
        ("checkbox", 1),
        ("title", 5),
        ("multi_select", "Rosso"),
        ("relation", "id-da-solo"),
        ("formula", 1),
        ("created_time", MOMENT),
    ],
)
def test_wrong_values_are_refused(kind, value) -> None:
    with pytest.raises(NotionKitError):
        to_notion(kind, value)


@pytest.mark.parametrize(
    ("icon", "expected"),
    [
        (None, None),
        ({"type": "emoji", "emoji": "🥨"}, "🥨"),
        ({"type": "external", "external": {"url": "https://e.com/i"}}, "https://e.com/i"),
        ({"type": "icon", "icon": {"name": "pizza", "color": "gray"}}, "pizza"),
    ],
)
def test_icons(icon, expected) -> None:
    assert icon_to_python(icon) == expected
