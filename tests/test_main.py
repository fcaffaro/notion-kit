from notion_kit.__main__ import main


def test_lists_databases_and_properties(notion, capsys) -> None:
    assert main([], notion) == 0
    assert "Film (" in capsys.readouterr().out
    assert main(["Film"], notion) == 0
    assert "Anno: number" in capsys.readouterr().out


def test_errors_are_short(notion, capsys) -> None:
    assert main(["Libri"], notion) == 1
    assert main([]) == 1
    errors = capsys.readouterr().err
    assert "«Libri»" in errors and "NOTION_TOKEN" in errors
