"""Unit tests for dashboards.setup_olist (SQL files, explicit axes, and Year/Month parameters)."""

from __future__ import annotations

from dashboards import setup, setup_olist


def test_every_olist_sql_file_exists_and_has_optional_filters() -> None:
    for page in setup_olist.OLIST_PAGES:
        for card in page.cards:
            sql_path = setup_olist.OLIST_SQL_ROOT / page.folder / card.sql_file
            assert sql_path.is_file(), f"missing SQL file: {sql_path}"
            sql = sql_path.read_text(encoding="utf-8")
            assert "{{year}}" in sql, f"missing {{year}} filter in {sql_path.name}"
            assert "{{month}}" in sql, f"missing {{month}} filter in {sql_path.name}"


def test_every_olist_chart_declares_explicit_axes() -> None:
    for page in setup_olist.OLIST_PAGES:
        for card in page.cards:
            if card.display in {"line", "bar", "row"}:
                dims = card.settings.get("graph.dimensions")
                metrics = card.settings.get("graph.metrics")
                assert isinstance(dims, list) and dims, f"{card.name} missing graph.dimensions"
                assert isinstance(metrics, list) and metrics, f"{card.name} missing graph.metrics"


def test_card_definition_and_dashcards_wire_year_and_month_filters() -> None:
    page = setup_olist.OLIST_PAGES[0]
    card = page.cards[0]
    definition = setup.card_definition(page, card, 3, sql_root=setup_olist.OLIST_SQL_ROOT)

    tags = definition["dataset_query"]["native"]["template-tags"]
    assert set(tags) == {"year", "month"}
    assert tags["year"]["type"] == "number"
    assert tags["month"]["type"] == "number"
    assert tags["year"]["required"] is False

    dashcards = setup.build_dashcards(
        page,
        [100 + i for i in range(len(page.cards))],
        year_param_id=setup_olist.YEAR_PARAM_ID,
        month_param_id=setup_olist.MONTH_PARAM_ID,
    )
    assert len(dashcards) == len(page.cards)
    for dc in dashcards:
        param_ids = [m["parameter_id"] for m in dc["parameter_mappings"]]
        assert param_ids == [setup_olist.YEAR_PARAM_ID, setup_olist.MONTH_PARAM_ID]
