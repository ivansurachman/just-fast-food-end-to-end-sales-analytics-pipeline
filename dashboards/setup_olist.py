"""Set up 4 JFF-style Olist Metabase pages with optional Year and Month filters.

    python dashboards/setup_olist.py
    python dashboards/setup_olist.py --dry-run

Reuses the Metabase HTTP client and formatting conventions from `dashboards/setup.py`, connects
to the isolated `Olist analytics (public)` database (`postgres:5432/analytics_public` as
`analytics_ro`), archives the retired single-page Olist validation dashboard, and verifies every
card both unfiltered and filtered by Year and Month.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Any, Final

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboards.setup import (  # noqa: E402
    BASE_URL,
    CardReport,
    CardSpec,
    Metabase,
    PageSpec,
    load_dotenv,
    mart_table_exists,
    percent_settings,
    share_pie_settings,
)

LOG = logging.getLogger("setup_olist")

OLIST_SQL_ROOT: Final = Path(__file__).parent / "olist"
DATABASE_NAME: Final = "Olist analytics (public)"
YEAR_PARAM_ID: Final = "olist_year"
MONTH_PARAM_ID: Final = "olist_month"

TEMPLATE_TAGS: Final[dict[str, Any]] = {
    "year": {
        "id": "olist-tag-year",
        "name": "year",
        "display-name": "Year",
        "type": "number",
        "required": False,
    },
    "month": {
        "id": "olist-tag-month",
        "name": "month",
        "display-name": "Month",
        "type": "number",
        "required": False,
    },
}

DASHBOARD_PARAMETERS: Final[list[dict[str, str]]] = [
    {"id": YEAR_PARAM_ID, "name": "Year", "slug": "year", "type": "number/="},
    {"id": MONTH_PARAM_ID, "name": "Month", "slug": "month", "type": "number/="},
]

RETIRED_DASHBOARDS: Final = ("Olist Public Validation (Apr 2018)",)
RETIRED_CARDS: Final = (
    "[Olist] Total Completed Orders",
    "[Olist] Total Net Sales (BRL)",
    "[Olist] Late Arrival Rate",
    "[Olist] Net Sales per Day (BRL)",
    "[Olist] Completed Orders per Day",
    "[Olist] Orders by Hour of Day",
    "[Olist] Refund & Cancellation Orders per Day",
    "[Olist] Top 10 Sellers by Net Sales (BRL)",
    "[Olist] Top 10 Products by Sales (BRL)",
)


def xy_settings(
    dimensions: list[str],
    metrics: list[str],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Ensure every line/bar chart explicitly declares X (dimensions) and Y (metrics) axes."""
    settings: dict[str, Any] = {
        "graph.dimensions": dimensions,
        "graph.metrics": metrics,
        **(extra or {}),
    }
    return settings


def brl_axis_settings(
    column: str, *, scale: float = 1e-3, suffix: str = " k", decimals: int = 1
) -> dict[str, Any]:
    return {
        "column_settings": {
            f'["name","{column}"]': {
                "number_style": "currency",
                "currency": "BRL",
                "currency_style": "symbol",
                "scale": scale,
                "suffix": suffix,
                "decimals": decimals,
            }
        },
        "graph.y_axis.auto_range": True,
    }


def brl_table_settings(*columns: str) -> dict[str, Any]:
    return {
        "column_settings": {
            f'["name","{column}"]': {
                "number_style": "currency",
                "currency": "BRL",
                "currency_style": "symbol",
                "currency_in_header": True,
                "decimals": 2,
            }
            for column in columns
        }
    }


OLIST_PAGES: Final = (
    PageSpec(
        name="Olist — Sales overview",
        folder="sales_overview",
        description=(
            "Olist net sales (BRL), completed orders, AOV, cancellation/refund rates, top sellers."
        ),
        cards=(
            CardSpec(
                "[Olist] Net sales per day",
                "net_sales_per_day.sql",
                "line",
                0,
                0,
                24,
                settings=xy_settings(
                    ["order_date"],
                    ["net_sales"],
                    brl_axis_settings("net_sales", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Completed orders",
                "completed_orders.sql",
                "bar",
                6,
                0,
                settings=xy_settings(
                    ["order_date"], ["completed_orders"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "[Olist] Average order value",
                "average_order_value.sql",
                "line",
                6,
                12,
                settings=xy_settings(
                    ["order_date"],
                    ["average_order_value"],
                    brl_axis_settings("average_order_value", scale=1.0, suffix="", decimals=2),
                ),
            ),
            CardSpec(
                "[Olist] Cancellation rate",
                "cancellation_rate.sql",
                "line",
                12,
                0,
                settings=xy_settings(
                    ["order_date"],
                    ["cancellation_rate"],
                    percent_settings("cancellation_rate"),
                ),
            ),
            CardSpec(
                "[Olist] Refund rate (closed days only)",
                "refund_rate.sql",
                "line",
                12,
                12,
                settings=xy_settings(
                    ["order_date"],
                    ["refund_rate"],
                    percent_settings("refund_rate"),
                ),
                description=(
                    "Excludes the newest 9 loaded days to mirror the JFF closed-window rule."
                ),
            ),
            CardSpec(
                "[Olist] Top 10 sellers by net sales",
                "top_sellers_by_net_sales.sql",
                "table",
                18,
                0,
                24,
                size_y=10,
                settings=brl_table_settings("net_sales"),
            ),
        ),
    ),
    PageSpec(
        name="Olist — Seller and channel",
        folder="seller_channel",
        description=(
            "Olist marketplace channel total and top/bottom 10 active sellers per day (BRL)."
        ),
        cards=(
            CardSpec(
                "[Olist] Net sales by channel",
                "net_sales_by_channel.sql",
                "bar",
                0,
                0,
                24,
                settings=xy_settings(
                    ["channel_key"],
                    ["net_sales"],
                    brl_axis_settings("net_sales", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Net sales per seller-day",
                "net_sales_per_seller_day.sql",
                "table",
                6,
                0,
                24,
                size_y=16,
                settings=brl_table_settings("net_sales_per_seller_day"),
                description=(
                    "Top 10 and bottom 10 active Olist sellers by net sales per expected day."
                ),
            ),
        ),
    ),
    PageSpec(
        name="Olist — Operations",
        folder="operations",
        description=(
            "Average hourly order volume by weekday, peak-hour seller load, and late arrival rate."
        ),
        cards=(
            CardSpec(
                "[Olist] Average orders by hour and weekday",
                "orders_by_hour.sql",
                "line",
                0,
                0,
                24,
                settings=xy_settings(["hour_local", "weekday"], ["average_orders"]),
                description=(
                    "Average order volume by hour of day and weekday across the selected window."
                ),
            ),
            CardSpec(
                "[Olist] Peak-hour load per seller",
                "peak_hour_load.sql",
                "table",
                6,
                0,
                size_y=11,
            ),
            CardSpec(
                "[Olist] Late arrival rate per day",
                "late_arrival_rate.sql",
                "line",
                6,
                12,
                settings=xy_settings(
                    ["order_date"],
                    ["late_arrival_rate"],
                    percent_settings("late_arrival_rate"),
                ),
                description="Share of orders flagged as late_arrival (approved on D+1).",
            ),
        ),
    ),
    PageSpec(
        name="Olist — Products",
        folder="products",
        description="Top 15 products by quantity, sales (BRL), share, and top-5 + Lainnya pie.",
        cards=(
            CardSpec(
                "[Olist] Top 15 products by quantity sold",
                "product_quantity.sql",
                "bar",
                0,
                0,
                size_y=7,
                settings=xy_settings(
                    ["product_key"], ["quantity"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "[Olist] Top 15 products by sales amount",
                "product_sales_amount.sql",
                "bar",
                0,
                12,
                size_y=7,
                settings=xy_settings(
                    ["product_key"],
                    ["line_amount"],
                    brl_axis_settings("line_amount", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Top 15 products sales share",
                "product_sales_share.sql",
                "bar",
                7,
                0,
                24,
                size_y=7,
                settings=xy_settings(["product_key"], ["share"], percent_settings("share")),
            ),
            CardSpec(
                "[Olist] Product sales share (pie)",
                "product_sales_share_pie.sql",
                "pie",
                14,
                0,
                24,
                size_y=10,
                settings=share_pie_settings("item_label", "line_amount"),
            ),
        ),
    ),
)


def card_definition(page: PageSpec, card: CardSpec, database_id: int) -> dict[str, Any]:
    """Build a Metabase card payload with explicit template-tags and visualization_settings."""
    sql = (OLIST_SQL_ROOT / page.folder / card.sql_file).read_text(encoding="utf-8")
    return {
        "name": card.name,
        "description": card.description or f"{page.name}: {card.sql_file}",
        "display": card.display,
        "visualization_settings": card.settings,
        "dataset_query": {
            "database": database_id,
            "type": "native",
            "native": {"query": sql, "template-tags": TEMPLATE_TAGS},
        },
    }


def upsert_olist_card(client: Metabase, definition: dict[str, Any]) -> int:
    """Create or overwrite an Olist card including visualization_settings."""
    name = definition["name"]
    for existing in client.search("card"):
        if existing.get("name") == name:
            client.request("PUT", f"/card/{existing['id']}", definition)
            LOG.info("card %s updated (id %s)", name, existing["id"])
            return int(existing["id"])
    _, created = client.request("POST", "/card", definition)
    LOG.info("card %s created (id %s)", name, created["id"])
    return int(created["id"])


def build_dashcards(page: PageSpec, card_ids: list[int]) -> list[dict[str, Any]]:
    """Build Metabase dashcard payloads wiring Year and Month dashboard filters to every card."""
    dashcards: list[dict[str, Any]] = []
    for index, (card, card_id) in enumerate(zip(page.cards, card_ids, strict=True), start=1):
        dashcards.append(
            {
                "id": -index,
                "card_id": card_id,
                "row": card.row,
                "col": card.col,
                "size_x": card.size_x,
                "size_y": card.size_y,
                "parameter_mappings": [
                    {
                        "parameter_id": YEAR_PARAM_ID,
                        "card_id": card_id,
                        "target": ["variable", ["template-tag", "year"]],
                    },
                    {
                        "parameter_id": MONTH_PARAM_ID,
                        "card_id": card_id,
                        "target": ["variable", ["template-tag", "month"]],
                    },
                ],
                "visualization_settings": {},
            }
        )
    return dashcards


def verify_card_query(
    client: Metabase, card_id: int, *, year: int | None = None, month: int | None = None
) -> tuple[int, str | None]:
    """Run one card query either unfiltered or with Year/Month template parameters."""
    params: list[dict[str, Any]] = []
    if year is not None:
        params.append(
            {
                "id": YEAR_PARAM_ID,
                "type": "number/=",
                "target": ["variable", ["template-tag", "year"]],
                "value": [year],
            }
        )
    if month is not None:
        params.append(
            {
                "id": MONTH_PARAM_ID,
                "type": "number/=",
                "target": ["variable", ["template-tag", "month"]],
                "value": [month],
            }
        )
    payload = {"parameters": params} if params else None
    try:
        _, result = client.request("POST", f"/card/{card_id}/query", payload)
    except RuntimeError as error:
        return 0, str(error)
    status = result.get("status")
    if status != "completed":
        return 0, str(result.get("error") or status)
    rows = (result.get("data") or {}).get("rows") or []
    return len(rows), None


def archive_retired_olist(client: Metabase) -> tuple[list[str], list[str]]:
    """Archive the retired temporary 1-page Olist dashboard and its old cards."""
    archived_dashboards: list[str] = []
    for dash in client.search("dashboard"):
        if dash.get("name") in RETIRED_DASHBOARDS:
            client.request("PUT", f"/dashboard/{dash['id']}", {"archived": True})
            archived_dashboards.append(str(dash["name"]))

    archived_cards: list[str] = []
    for card in client.search("card"):
        if card.get("name") in RETIRED_CARDS:
            client.request("PUT", f"/card/{card['id']}", {"archived": True})
            archived_cards.append(str(card["name"]))
    return archived_dashboards, archived_cards


def setup_olist_pages(
    client: Metabase, database_id: int
) -> tuple[list[tuple[str, int, int]], CardReport]:
    """Create/update the 4 Olist dashboards and verify each card across filter modes."""
    pages: list[tuple[str, int, int]] = []
    report = CardReport()
    for page in OLIST_PAGES:
        card_ids: list[int] = []
        for card in page.cards:
            card_id = upsert_olist_card(client, card_definition(page, card, database_id))
            card_ids.append(card_id)

            all_rows, err_all = verify_card_query(client, card_id)
            apr_rows, err_apr = verify_card_query(client, card_id, year=2018, month=4)
            may_rows, err_may = verify_card_query(client, card_id, year=2018, month=5)
            report.checked += 1
            errs = [e for e in (err_all, err_apr, err_may) if e]
            if errs:
                report.problems.append((card.name, "; ".join(errs)))
            elif all_rows and apr_rows and may_rows:
                report.with_rows += 1
            else:
                report.problems.append(
                    (card.name, f"empty rows (all={all_rows}, apr={apr_rows}, may={may_rows})")
                )

        dashboard = client.ensure_dashboard(page)
        client.request(
            "PUT",
            f"/dashboard/{dashboard['id']}",
            {
                "description": page.description,
                "parameters": DASHBOARD_PARAMETERS,
                "dashcards": build_dashcards(page, card_ids),
            },
        )
        LOG.info(
            "dashboard %s (id %s) updated (%d cards)", page.name, dashboard["id"], len(card_ids)
        )
        pages.append((page.name, int(dashboard["id"]), len(card_ids)))
    return pages, report


def main(dry_run: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    env = {**load_dotenv(), **os.environ}
    email = env["MB_ADMIN_EMAIL"]
    password = env["MB_ADMIN_PASSWORD"]

    client = Metabase()
    client.wait_healthy()
    if dry_run:
        LOG.info("healthy at %s, would set up %d Olist pages", BASE_URL, len(OLIST_PAGES))
        return 0

    client.login(email, password)
    database_id = client.database_id(
        DATABASE_NAME,
        {
            "engine": "postgres",
            "name": DATABASE_NAME,
            "details": {
                "host": "postgres",
                "port": 5432,
                "dbname": "analytics_public",
                "user": "analytics_ro",
                "password": env["POSTGRES_ANALYTICS_RO_PASSWORD"],
                "ssl": False,
            },
            "is_full_sync": True,
            "is_sample": False,
            "auto_run_queries": True,
            "schedules": {},
        },
    )

    if not mart_table_exists(client, database_id):
        print(
            "analytics_public has no mart_sales_day_branch_channel; "
            "run tools/run_olist_backfill.py first."
        )
        return 1

    pages, report = setup_olist_pages(client, database_id)
    archived_dashes, archived_cards = archive_retired_olist(client)
    for name, dashboard_id, count in pages:
        print(f"{name}: {BASE_URL}/dashboard/{dashboard_id} ({count} cards)")
    if archived_dashes or archived_cards:
        print(
            f"archived {len(archived_dashes)} dashboard(s) and "
            f"{len(archived_cards)} old Olist card(s)"
        )
    for name, err in report.problems:
        print(f"card {name} failed: {err}")
    print(
        f"{report.checked} Olist cards checked (all + 2018-04 + 2018-05), "
        f"{report.with_rows} returned rows in all 3 modes, {len(report.problems)} failed"
    )
    return 1 if report.problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    raise SystemExit(main(parser.parse_args().dry_run))
