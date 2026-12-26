import httpx
import pytest
from notion_client.errors import APIResponseError

from conftest import DB_ID, SOURCE_ID, FakeNotion, row
from notion_kit import Notion, NotionKitError
from notion_kit.core.client import _parse_id

HEX = "0123456789abcdef0123456789abcdef"
DASHED = "01234567-89ab-cdef-0123-456789abcdef"


def test_token_and_version_are_sent(monkeypatch, fake) -> None:
    with pytest.raises(NotionKitError, match="NOTION_TOKEN"):
        Notion()
    monkeypatch.setenv("NOTION_TOKEN", "segreta")
    Notion(http_client=httpx.Client(transport=httpx.MockTransport(fake))).databases()
    assert fake.headers["Authorization"] == "Bearer segreta"
    assert fake.headers["Notion-Version"] == "2026-03-11"


@pytest.mark.parametrize(
    "ref",
    [
        "Film",
        " film ",
        DB_ID,
        DB_ID.replace("-", ""),
        SOURCE_ID,
        f"https://www.notion.so/io/{DB_ID.replace('-', '')}?v={HEX}",
    ],
)
def test_database_by_name_link_or_id(notion, ref) -> None:
    database = notion.database(ref)
    assert (database.id, database.name) == (SOURCE_ID, "Film")
    assert database.properties["Anno"] == "number"


def test_database_names_must_be_exact_and_unique(notion, fake) -> None:
    with pytest.raises(NotionKitError, match="condiviso"):
        notion.database("Fil")
    fake.sources.append(FakeNotion.source(DB_ID, "Film"))
    with pytest.raises(NotionKitError, match=DB_ID):
        notion.database("Film")
    with pytest.raises(NotionKitError, match="più tabelle"):
        notion.database(DB_ID)


@pytest.mark.parametrize(
    ("ref", "page", "expected"),
    [
        ("Film", False, None),
        (HEX, False, DASHED),
        (f"https://www.notion.so/Il-mio-film-{HEX}", True, DASHED),
        (f"https://www.notion.so/{'f' * 32}?v={'e' * 32}&p={HEX}&pm=s", True, DASHED),
        (f"https://www.notion.so/{HEX}?v={'e' * 32}", False, DASHED),
    ],
)
def test_parse_id(ref, page, expected) -> None:
    assert _parse_id(ref, page=page) == expected


def test_all_rows_are_read_across_pages(film, fake) -> None:
    fake.rows = {r["id"]: r for r in (row(n, f"Film {n}") for n in range(250))}
    titles = [page.title for page in film]
    assert len(set(titles)) == len(titles) == 250
    assert [b.get("start_cursor") for b in fake.sent("POST")[1:]] == [None, "100", "200"]


def test_where_sends_filter_sort_and_limit(film, fake) -> None:
    fake.rows = {r["id"]: r for r in (row(n, f"Film {n}") for n in range(250))}
    assert len(film.where(Anno__gte=1979, sort="-Anno", limit=120)) == 120
    first, second = fake.sent("POST")[1:]
    assert first["filter"] == {"property": "Anno", "number": {"greater_than_or_equal_to": 1979}}
    assert first["sorts"] == [{"property": "Anno", "direction": "descending"}]
    assert (first["page_size"], second["page_size"]) == (100, 20)


def test_first(film, fake) -> None:
    assert film.first(Titolo="Alien").title == "Alien"
    fake.rows = {}
    assert film.first(Titolo="Alien") is None


def test_results_cut_by_notion_are_an_error(film, fake) -> None:
    status = {"type": "incomplete", "incomplete_reason": "query_result_limit_reached"}
    answer = {"results": [], "has_more": False, "next_cursor": None, "request_status": status}
    fake.answers = [httpx.Response(200, json=answer)]
    with pytest.raises(NotionKitError, match="10.000"):
        list(film)


def test_add(film, fake) -> None:
    page = film.add({"Visto il": None}, Titolo="Heat", Anno=1995, icon="🔥", markdown="# Bello")
    assert (page.title, page["Anno"], page.icon) == ("Heat", 1995, "🔥")
    body = fake.sent("POST")[-1]
    assert body["parent"] == {"type": "data_source_id", "data_source_id": SOURCE_ID}
    assert (body["markdown"], body["markdown_version"]) == ("# Bello", "v2")
    with pytest.raises(NotionKitError, match="«Anno»"):
        film.add(Ano=1995)


def test_page_values_and_changes(notion, fake) -> None:
    page = notion.page(row(1, "")["id"])
    assert (page["Anno"], page["Stato"], page.icon) == (1979, None, None)
    page["Stato"] = "Visto"
    page.update({"Visto il": "2026-01-05"}, Anno=1980)
    page.icon = "👽"
    page.cover = "https://example.com/a.jpg"
    assert (page["Stato"], page["Anno"], page.icon) == ("Visto", 1980, "👽")
    assert page.cover == "https://example.com/a.jpg"
    assert dict(page)["Titolo"] == "Alien"
    assert len(fake.sent("PATCH")) == 4
    page.icon = None
    assert page.icon is None
    page.trash()
    assert fake.sent("PATCH")[-1] == {"in_trash": True}


def test_long_relations_are_completed(notion, fake) -> None:
    raw = row(1, "Alien", Attori=[{"id": "a"}])
    raw["properties"]["Attori"] |= {"id": "f%5C%3Ap", "has_more": True}
    fake.rows = {raw["id"]: raw}
    page = notion.page(raw["id"])

    def items(*ids):
        return [{"type": "relation", "relation": {"id": i}} for i in ids]

    fake.answers = [
        httpx.Response(
            200, json={"results": items("a", "b"), "has_more": True, "next_cursor": "x"}
        ),
        httpx.Response(200, json={"results": items("c"), "has_more": False, "next_cursor": None}),
    ]
    assert page["Attori"] == page["Attori"] == ["a", "b", "c"]
    _, path, _, query = fake.requests[-1]
    assert path == f"pages/{page.id}/properties/f%5C%3Ap"
    assert query["start_cursor"] == ["x"]


def test_markdown(notion, fake) -> None:
    page = notion.page(row(1, "")["id"])
    assert page.markdown == "# Note"
    assert fake.requests[-1][3] == {"markdown_version": ["v2"]}
    page.markdown = "Nuovo"
    page.append("Fine")
    replace, insert = fake.sent("PATCH")
    assert (replace["replace_content"], replace["markdown_version"]) == ({"new_str": "Nuovo"}, "v2")
    assert insert["insert_content"] == {"content": "Fine", "position": {"type": "end"}}


def test_incomplete_markdown_warns(notion, fake) -> None:
    page = notion.page(row(1, "")["id"])
    fake.answers = [httpx.Response(200, json={"markdown": "inizio", "truncated": True})]
    with pytest.warns(UserWarning, match="incompleto"):
        assert page.markdown == "inizio"


def test_rate_limits_are_waited_out(film, fake) -> None:
    error = {"object": "error", "status": 429, "code": "rate_limited", "message": "Piano"}
    fake.answers = [httpx.Response(429, json=error, headers={"Retry-After": "0"})] * 3
    assert len(film.where()) == 2


def test_other_errors_from_notion_pass_through(notion) -> None:
    with pytest.raises(APIResponseError, match="Non c'è"):
        notion.page(HEX)
