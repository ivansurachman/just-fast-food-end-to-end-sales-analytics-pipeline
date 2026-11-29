"""dashboards.setup: the mart pre-check, the per-card run, and the pages that report a failure."""

from __future__ import annotations

import pytest

from dashboards import setup


class FakeMetabase(setup.Metabase):
    """Metabase with every HTTP call replaced by a canned answer keyed by (method, path)."""

    def __init__(self, answers: dict[tuple[str, str], object]) -> None:
        super().__init__()
        self.answers = answers
        self.calls: list[tuple[str, str]] = []

    def request(
        self, method: str, path: str, payload: dict[str, object] | None = None
    ) -> tuple[int, object]:
        self.calls.append((method, path))
        return 200, self.answers[(method, path)]


def test_mart_table_exists_true_when_metabase_says_so() -> None:
    answer = {"status": "completed", "data": {"rows": [[True]]}}
    client = FakeMetabase({("POST", "/dataset"): answer})

    assert setup.mart_table_exists(client, 2) is True
    assert client.calls == [("POST", "/dataset")]


def test_mart_table_exists_false_when_the_table_is_missing() -> None:
    answer = {"status": "completed", "data": {"rows": [[False]]}}
    client = FakeMetabase({("POST", "/dataset"): answer})

    assert setup.mart_table_exists(client, 2) is False


def test_mart_table_check_raises_on_a_failed_query() -> None:
    answer = {"status": "failed", "error": "connection refused"}
    client = FakeMetabase({("POST", "/dataset"): answer})

    with pytest.raises(RuntimeError, match="connection refused"):
        setup.mart_table_exists(client, 2)


def test_verify_card_counts_the_rows() -> None:
    answer = {"status": "completed", "data": {"rows": [[1], [2], [3]]}}
    client = FakeMetabase({("POST", "/card/7/query"): answer})

    assert setup.verify_card(client, "Net sales per day", 7) == (3, None)


def test_verify_card_returns_the_error_text() -> None:
    answer = {"status": "failed", "error": "relation mart_sales_day_branch_channel does not exist"}
    client = FakeMetabase({("POST", "/card/7/query"): answer})

    assert setup.verify_card(client, "Net sales per day", 7) == (0, answer["error"])


def test_verify_card_turns_an_http_error_into_text() -> None:
    class Broken(FakeMetabase):
        def request(
            self, method: str, path: str, payload: dict[str, object] | None = None
        ) -> tuple[int, object]:
            raise RuntimeError("POST /card/7/query -> 400: bad query")

    rows, error = setup.verify_card(Broken({}), "Net sales per day", 7)

    assert rows == 0
    assert error is not None and "400" in error


def test_setup_pages_reports_what_was_checked_and_what_failed() -> None:
    answers: dict[tuple[str, str], object] = {
        ("POST", "/card/1/query"): {"status": "completed", "data": {"rows": [[1], [2]]}},
        ("POST", "/card/2/query"): {"status": "failed", "error": "boom"},
        ("PUT", "/dashboard/99"): {},
    }

    class Client(FakeMetabase):
        def ensure_card(self, name: str, definition: dict[str, object]) -> int:
            return 2 if name == "Completed orders" else 1

        def ensure_dashboard(self, page: setup.PageSpec) -> dict[str, object]:
            return {"id": 99}

    pages, report = setup.setup_pages(Client(answers), 2)

    assert report.checked == sum(len(page.cards) for page in setup.PAGES)
    assert report.with_rows == report.checked - 1
    assert [name for name, _error in report.problems] == ["Completed orders"]
    assert report.problems[0][1] == "boom"
    assert pages[0][1] == 99


def test_percent_settings_format_the_column() -> None:
    settings = setup.percent_settings("share")

    assert settings["column_settings"]['["name","share"]'] == {
        "number_style": "percent",
        "decimals": 1,
    }
    assert settings["graph.y_axis.auto_range"] is True


def test_rupiah_axis_settings_scale_the_value_and_label_the_currency() -> None:
    settings = setup.rupiah_axis_settings("net_sales", scale=1e-9, suffix=" B", decimals=2)

    assert settings["column_settings"]['["name","net_sales"]'] == {
        "number_style": "currency",
        "currency": "IDR",
        "currency_style": "symbol",
        "scale": 1e-9,
        "suffix": " B",
        "decimals": 2,
    }
    assert settings["graph.y_axis.auto_range"] is True


def test_share_pie_settings_pick_the_dimension_and_metric() -> None:
    settings = setup.share_pie_settings("channel_key", "share")

    assert settings["pie.dimension"] == "channel_key"
    assert settings["pie.metric"] == "share"
    assert settings["pie.percent_visibility"] == "legend"
    assert settings["pie.decimal_places"] == 1
    assert settings["pie.show_total"] is False
    assert settings["column_settings"]['["name","share"]'] == {
        "number_style": "percent",
        "decimals": 1,
    }
    assert "pie.slice_threshold" not in settings

    grouped = setup.share_pie_settings("menu_item_key", "share", slice_threshold=2)
    assert grouped["pie.slice_threshold"] == 2


def test_rupiah_table_settings_put_the_unit_in_each_header() -> None:
    settings = setup.rupiah_table_settings("net_sales", "cogs_amount")

    for column in ("net_sales", "cogs_amount"):
        assert settings["column_settings"][f'["name","{column}"]'] == {
            "number_style": "currency",
            "currency": "IDR",
            "currency_style": "symbol",
            "currency_in_header": True,
            "decimals": 0,
        }


def test_percent_settings_pin_the_axis_when_a_minimum_is_given() -> None:
    settings = setup.percent_settings("coverage", y_min=0.9, y_max=1.0)

    assert settings["column_settings"]['["name","coverage"]'] == {
        "number_style": "percent",
        "decimals": 1,
    }
    assert settings["graph.y_axis.auto_range"] is False
    assert settings["graph.y_axis.min"] == 0.9
    assert settings["graph.y_axis.max"] == 1.0


def test_card_definition_carries_the_card_settings() -> None:
    page = setup.PAGES[0]
    card = next(c for c in page.cards if c.name == "Cancellation rate")

    definition = setup.card_definition(page, card, 2)

    assert definition["visualization_settings"] == setup.percent_settings("cancellation_rate")


def test_card_definition_uses_the_card_description_when_it_has_one() -> None:
    page = setup.PAGES[0]
    card = next(c for c in page.cards if c.name.startswith("Refund rate"))

    definition = setup.card_definition(page, card, 2)

    assert str(definition["description"]).startswith("Refunds arrive up to 8 days")


def test_ensure_card_sends_settings_only_for_cards_that_define_them() -> None:
    payloads: list[dict[str, object]] = []

    class Client(FakeMetabase):
        def search(self, model: str) -> list[dict[str, object]]:
            return [{"name": "Card", "id": 5}]

        def request(
            self, method: str, path: str, payload: dict[str, object] | None = None
        ) -> tuple[int, object]:
            payloads.append(payload or {})
            return 200, {}

    client = Client({})
    plain = {"name": "Card", "description": "d", "display": "line", "dataset_query": {"q": 1}}
    formatted = {**plain, "visualization_settings": setup.percent_settings("x")}

    client.ensure_card("Card", {**plain, "visualization_settings": {}})
    client.ensure_card("Card", formatted)

    assert "visualization_settings" not in payloads[0], "a UI setting on a plain card must survive"
    assert payloads[1]["visualization_settings"] == setup.percent_settings("x")


def test_archive_retired_archives_only_the_replaced_cards() -> None:
    calls: list[tuple[str, str, object]] = []

    class Client(FakeMetabase):
        def search(self, model: str) -> list[dict[str, object]]:
            return [
                {"name": "Refund rate", "id": 46},
                {"name": "Item sales mix", "id": 53},
                {"name": "Orders by hour and weekday", "id": 50},
                {"name": "Net sales per day", "id": 40},
            ]

        def request(
            self, method: str, path: str, payload: dict[str, object] | None = None
        ) -> tuple[int, object]:
            calls.append((method, path, payload))
            return 200, {}

    archived = setup.archive_retired(Client({}))

    assert archived == ["Refund rate", "Item sales mix", "Orders by hour and weekday"]
    assert calls == [
        ("PUT", "/card/46", {"archived": True}),
        ("PUT", "/card/53", {"archived": True}),
        ("PUT", "/card/50", {"archived": True}),
    ]


def test_orphan_cards_lists_only_unknown_cards_in_the_analytics_database() -> None:
    class Client(FakeMetabase):
        def search(self, model: str) -> list[dict[str, object]]:
            return [
                {"name": "Net sales per day", "database_id": 2},
                {"name": "Random question", "database_id": 2},
                {"name": "Sample question", "database_id": 1},
                {"name": "Orders by hour and weekday", "database_id": 2},
            ]

    assert setup.orphan_cards(Client({}), 2) == ["Random question"]


def test_main_stops_before_the_cards_when_the_mart_is_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Client(FakeMetabase):
        def wait_healthy(self, timeout_s: int = 300) -> None:
            return None

        def setup_token(self) -> str | None:
            return None

        def login(self, email: str, password: str) -> None:
            return None

        def database_id(self, name: str, create: dict[str, object] | None) -> int:
            return 2

    missing = {"status": "completed", "data": {"rows": [[False]]}}
    monkeypatch.setattr(setup, "Metabase", lambda: Client({("POST", "/dataset"): missing}))
    monkeypatch.setenv("MB_ADMIN_EMAIL", "admin@example.com")
    monkeypatch.setenv("MB_ADMIN_PASSWORD", "secret-password")
    monkeypatch.setenv("POSTGRES_ANALYTICS_RO_PASSWORD", "secret-password")

    code = setup.main(dry_run=False)

    assert code == 1
    assert "run the backfill first" in capsys.readouterr().out
