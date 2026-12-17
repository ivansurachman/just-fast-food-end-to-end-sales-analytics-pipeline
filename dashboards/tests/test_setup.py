"""dashboards.setup: mart pre-check, card setup, axis/filter verification, and archival."""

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


def test_every_jff_sql_file_exists_and_has_optional_filters() -> None:
    for page in setup.PAGES:
        for card in page.cards:
            sql_path = setup.DASHBOARD_HOME / page.folder / card.sql_file
            assert sql_path.is_file(), f"missing SQL file: {sql_path}"
            sql = sql_path.read_text(encoding="utf-8")
            assert "{{year}}" in sql, f"missing {{year}} filter in {sql_path.name}"
            assert "{{month}}" in sql, f"missing {{month}} filter in {sql_path.name}"


def test_every_jff_chart_declares_explicit_axes() -> None:
    for page in setup.PAGES:
        for card in page.cards:
            if card.display in {"line", "bar", "row"}:
                dims = card.settings.get("graph.dimensions")
                metrics = card.settings.get("graph.metrics")
                assert isinstance(dims, list) and dims, f"{card.name} missing graph.dimensions"
                assert isinstance(metrics, list) and metrics, f"{card.name} missing graph.metrics"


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
    assert "boom" in report.problems[0][1]
    assert pages[0][1] == 99


def test_rupiah_table_settings_supports_mini_bar() -> None:
    settings = setup.rupiah_table_settings("net_sales", "cogs_amount", mini_bar_col="net_sales")

    assert settings["column_settings"]['["name","net_sales"]']["show_mini_bar"] is True
    assert "show_mini_bar" not in settings["column_settings"]['["name","cogs_amount"]']


def test_percent_settings_pin_the_axis_when_a_minimum_is_given() -> None:
    settings = setup.percent_settings("coverage", y_min=0.9, y_max=1.0)

    assert settings["graph.y_axis.auto_range"] is False
    assert settings["graph.y_axis.min"] == 0.9
    assert settings["graph.y_axis.max"] == 1.0


def test_diverging_lift_settings_separates_positive_and_negative_series() -> None:
    settings = setup.diverging_lift_settings()

    assert settings["graph.metrics"] == ["positive_lift", "negative_lift"]
    assert settings["series_settings"]["positive_lift"]["color"] == "#48A8C4"
    assert settings["series_settings"]["negative_lift"]["color"] == "#EF6C57"


def test_archive_retired_archives_replaced_cards() -> None:
    calls: list[tuple[str, str, object]] = []

    class Client(FakeMetabase):
        def search(self, model: str) -> list[dict[str, object]]:
            return [
                {"name": "Refund rate", "id": 46},
                {"name": "Net sales share by channel", "id": 48},
                {"name": "Net sales per day", "id": 40},
            ]

        def request(
            self, method: str, path: str, payload: dict[str, object] | None = None
        ) -> tuple[int, object]:
            calls.append((method, path, payload))
            return 200, {}

    archived = setup.archive_retired(Client({}))

    assert archived == ["Refund rate", "Net sales share by channel"]
    assert calls == [
        ("PUT", "/card/46", {"archived": True}),
        ("PUT", "/card/48", {"archived": True}),
    ]


def test_orphan_cards_lists_only_unknown_cards_in_the_analytics_database() -> None:
    class Client(FakeMetabase):
        def search(self, model: str) -> list[dict[str, object]]:
            return [
                {"name": "Total net sales", "database_id": 2},
                {"name": "Random question", "database_id": 2},
                {"name": "Sample question", "database_id": 1},
                {"name": "Item sales share", "database_id": 2},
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
