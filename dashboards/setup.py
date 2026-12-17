"""Set up the 5 redesigned JFF Metabase pages with KPI scorecards, Row charts, and time filters.

    python dashboards/setup.py            # from the repo root, with the stack up
    python dashboards/setup.py --dry-run  # print what it would do

Idempotent and *updating*: replaces the SQL, visualization settings, and layout of every card,
connects global Year and Month dashboard filters across all 5 pages, archives replaced cards in
`RETIRED`, and verifies every card both unfiltered and filtered (2026-10 and 2026-11).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

LOG = logging.getLogger("setup_metabase")

BASE_URL: Final = "http://localhost:3000"
DASHBOARD_HOME: Final = Path(__file__).parent
DATABASE_NAME: Final = "JFF analytics"
MART_TABLE: Final = "mart_sales_day_branch_channel"
YEAR_PARAM_ID: Final = "jff_year"
MONTH_PARAM_ID: Final = "jff_month"

TEMPLATE_TAGS: Final[dict[str, Any]] = {
    "year": {
        "id": "tag-year",
        "name": "year",
        "display-name": "Year",
        "type": "number",
        "required": False,
    },
    "month": {
        "id": "tag-month",
        "name": "month",
        "display-name": "Month",
        "type": "number",
        "required": False,
    },
}

JFF_PARAMETERS: Final[list[dict[str, str]]] = [
    {"id": YEAR_PARAM_ID, "name": "Year", "slug": "year", "type": "number/="},
    {"id": MONTH_PARAM_ID, "name": "Month", "slug": "month", "type": "number/="},
]


@dataclass(frozen=True)
class CardSpec:
    """One question: its name, its SQL file under the page folder, and its 24-col grid position."""

    name: str
    sql_file: str
    display: str
    row: int
    col: int
    size_x: int = 12
    size_y: int = 6
    settings: dict[str, Any] = field(default_factory=dict)
    description: str | None = None


@dataclass(frozen=True)
class PageSpec:
    """One Metabase dashboard and the cards that live on it."""

    name: str
    folder: str
    description: str
    cards: tuple[CardSpec, ...]


def xy_settings(
    dimensions: list[str],
    metrics: list[str],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Explicit X (dimensions) and Y (metrics) settings so Metabase never prompts for axes."""
    return {
        "graph.dimensions": dimensions,
        "graph.metrics": metrics,
        **(extra or {}),
    }


def percent_settings(
    column: str, *, y_min: float | None = None, y_max: float | None = None
) -> dict[str, Any]:
    """Metabase settings for a fraction column shown as a percentage with one decimal."""
    settings: dict[str, Any] = {
        "column_settings": {f'["name","{column}"]': {"number_style": "percent", "decimals": 1}}
    }
    if y_min is None:
        settings["graph.y_axis.auto_range"] = True
    else:
        settings["graph.y_axis.auto_range"] = False
        settings["graph.y_axis.min"] = y_min
        if y_max is not None:
            settings["graph.y_axis.max"] = y_max
    return settings


def rupiah_axis_settings(
    column: str, *, scale: float, suffix: str, decimals: int
) -> dict[str, Any]:
    """Metabase settings for a scaled rupiah chart axis (e.g. `Rp 0.80 B`, `Rp 67.5 k`)."""
    return {
        "column_settings": {
            f'["name","{column}"]': {
                "number_style": "currency",
                "currency": "IDR",
                "currency_style": "symbol",
                "scale": scale,
                "suffix": suffix,
                "decimals": decimals,
            }
        },
        "graph.y_axis.auto_range": True,
    }


def currency_scalar_settings(
    column: str, *, currency: str = "IDR", decimals: int = 0
) -> dict[str, Any]:
    """Metabase settings for a currency KPI scorecard (`Number`)."""
    return {
        "column_settings": {
            f'["name","{column}"]': {
                "number_style": "currency",
                "currency": currency,
                "currency_style": "symbol",
                "decimals": decimals,
            }
        }
    }


def percent_scalar_settings(column: str, *, decimals: int = 1) -> dict[str, Any]:
    """Metabase settings for a percentage KPI scorecard (`Number`)."""
    return {
        "column_settings": {
            f'["name","{column}"]': {"number_style": "percent", "decimals": decimals}
        }
    }


def rupiah_table_settings(*columns: str, mini_bar_col: str | None = None) -> dict[str, Any]:
    """Metabase settings for rupiah table columns, with optional native mini-bar on one column."""
    col_settings: dict[str, Any] = {}
    for column in columns:
        cfg: dict[str, Any] = {
            "number_style": "currency",
            "currency": "IDR",
            "currency_style": "symbol",
            "currency_in_header": True,
            "decimals": 0,
        }
        if mini_bar_col == column:
            cfg["show_mini_bar"] = True
        col_settings[f'["name","{column}"]'] = cfg
    return {"column_settings": col_settings}


def share_pie_settings(dimension: str, metric: str) -> dict[str, Any]:
    """Metabase settings for a pie chart showing percentages inside each slice."""
    return {
        "pie.dimension": dimension,
        "pie.metric": metric,
        "pie.percent_visibility": "inside",
        "pie.decimal_places": 2,
        "pie.show_legend": True,
        "pie.show_total": False,
    }


def diverging_lift_settings() -> dict[str, Any]:
    """Diverging color and percent settings for positive vs negative AOV lift series."""
    return {
        **xy_settings(
            ["promo_name"],
            ["positive_lift", "negative_lift"],
            {"graph.y_axis.auto_range": True},
        ),
        "series_settings": {
            "positive_lift": {"color": "#48A8C4", "title": "Positive Lift"},
            "negative_lift": {"color": "#EF6C57", "title": "Negative Lift"},
        },
        "column_settings": {
            '["name","positive_lift"]': {"number_style": "percent", "decimals": 1},
            '["name","negative_lift"]': {"number_style": "percent", "decimals": 1},
        },
    }


RETIRED: Final = (
    "Refund rate",
    "Item sales mix",
    "Orders by hour and weekday",
    "Net sales share by channel",
    "Average orders by hour and weekday",
    "Branch reporting coverage",
    "Item quantity sold",
    "Item sales amount",
    "Item sales share",
    "Item sales share (pie)",
)

PAGES: Final = (
    PageSpec(
        name="Sales overview",
        folder="sales_overview",
        description=(
            "KPI scorecards, daily net sales, orders, AOV, rates, channels, and payment mix."
        ),
        cards=(
            CardSpec(
                "Total net sales",
                "kpi_net_sales.sql",
                "scalar",
                0,
                0,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("total_net_sales"),
            ),
            CardSpec("Total completed orders", "kpi_completed_orders.sql", "scalar", 0, 6, 6, 4),
            CardSpec(
                "Overall AOV",
                "kpi_aov.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("overall_aov"),
            ),
            CardSpec(
                "Refund rate (closed days)",
                "kpi_refund_rate.sql",
                "scalar",
                0,
                18,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("overall_refund_rate", decimals=2),
            ),
            CardSpec(
                "Net sales per day",
                "net_sales_per_day.sql",
                "line",
                4,
                0,
                size_x=16,
                size_y=6,
                settings=xy_settings(
                    ["order_date"],
                    ["net_sales"],
                    rupiah_axis_settings("net_sales", scale=1e-9, suffix=" B", decimals=2),
                ),
            ),
            CardSpec(
                "Orders by channel",
                "orders_by_channel.sql",
                "row",
                4,
                16,
                size_x=8,
                size_y=6,
                settings=xy_settings(
                    ["channel_key"], ["orders"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "Completed orders",
                "completed_orders.sql",
                "line",
                10,
                0,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"], ["completed_orders"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "Average order value",
                "average_order_value.sql",
                "line",
                10,
                12,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"],
                    ["average_order_value"],
                    rupiah_axis_settings(
                        "average_order_value", scale=1e-3, suffix=" k", decimals=1
                    ),
                ),
                description=(
                    "The step on 15 Oct is PRM-06 (25% off, 1–14 Oct) ending: discount per order "
                    "fell from ~Rp 5.3k to Rp 1.4k while gross per order stayed flat."
                ),
            ),
            CardSpec(
                "Cancellation rate",
                "cancellation_rate.sql",
                "line",
                16,
                0,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"],
                    ["cancellation_rate"],
                    percent_settings("cancellation_rate"),
                ),
            ),
            CardSpec(
                "Refund rate (closed days only)",
                "refund_rate.sql",
                "line",
                16,
                12,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"], ["refund_rate"], percent_settings("refund_rate")
                ),
                description=(
                    "Refunds arrive up to 8 days after the order, so newest 9 days are excluded."
                ),
            ),
            CardSpec(
                "Top 10 branches by net sales",
                "top_branches_by_net_sales.sql",
                "table",
                22,
                0,
                size_x=14,
                size_y=9,
                settings=rupiah_table_settings("net_sales", mini_bar_col="net_sales"),
            ),
            CardSpec(
                "Net sales by payment method",
                "net_sales_by_payment_method.sql",
                "row",
                22,
                14,
                size_x=10,
                size_y=9,
                settings=xy_settings(
                    ["payment_method"],
                    ["net_sales"],
                    rupiah_axis_settings("net_sales", scale=1e-9, suffix=" B", decimals=2),
                ),
            ),
        ),
    ),
    PageSpec(
        name="Channel and branch",
        folder="channel_branch",
        description=(
            "Channel mix, contribution margin, and net sales per branch-day with branch names."
        ),
        cards=(
            CardSpec(
                "Channel net sales",
                "kpi_channel_net_sales.sql",
                "scalar",
                0,
                0,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("channel_net_sales"),
            ),
            CardSpec(
                "Total contribution margin",
                "kpi_contribution_margin.sql",
                "scalar",
                0,
                6,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("total_contribution_margin"),
            ),
            CardSpec(
                "Weighted margin %",
                "kpi_weighted_margin_pct.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("weighted_margin_pct"),
            ),
            CardSpec("Active branches", "kpi_active_branches.sql", "scalar", 0, 18, 6, 4),
            CardSpec(
                "Net sales by channel",
                "net_sales_by_channel.sql",
                "row",
                4,
                0,
                size_x=12,
                size_y=8,
                settings=xy_settings(
                    ["channel_key"],
                    ["net_sales"],
                    rupiah_axis_settings("net_sales", scale=1e-9, suffix=" B", decimals=2),
                ),
            ),
            CardSpec(
                "Net sales share by channel (pie)",
                "net_sales_by_channel.sql",
                "pie",
                4,
                12,
                size_x=12,
                size_y=8,
                settings=share_pie_settings("channel_key", "net_sales"),
            ),
            CardSpec(
                "Channel contribution margin %",
                "channel_contribution_margin_pct.sql",
                "row",
                12,
                0,
                size_x=8,
                size_y=7,
                settings=xy_settings(
                    ["channel_key"],
                    ["contribution_margin_pct"],
                    percent_settings("contribution_margin_pct"),
                ),
            ),
            CardSpec(
                "Channel contribution margin",
                "channel_contribution_margin.sql",
                "table",
                12,
                8,
                size_x=16,
                size_y=7,
                settings=rupiah_table_settings(
                    "net_sales",
                    "cogs_amount",
                    "commission_amount",
                    "contribution_margin",
                ),
            ),
            CardSpec(
                "Net sales per branch-day",
                "net_sales_per_branch_day.sql",
                "table",
                19,
                0,
                size_x=24,
                size_y=12,
                settings=rupiah_table_settings(
                    "net_sales_per_branch_day", mini_bar_col="net_sales_per_branch_day"
                ),
                description="Top 10 and bottom 10 branches by net sales per expected day.",
            ),
        ),
    ),
    PageSpec(
        name="Operations",
        folder="operations",
        description=(
            "Weekday vs Weekend hourly pattern, peak-hour seller/branch load, and coverage SLA."
        ),
        cards=(
            CardSpec("Operations total orders", "kpi_total_orders.sql", "scalar", 0, 0, 6, 4),
            CardSpec("Peak hour orders (avg)", "kpi_peak_hour_avg.sql", "scalar", 0, 6, 6, 4),
            CardSpec(
                "Overall reporting coverage",
                "kpi_overall_coverage.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("overall_coverage", decimals=2),
            ),
            CardSpec("Active branches (ops)", "kpi_active_branches_ops.sql", "scalar", 0, 18, 6, 4),
            CardSpec(
                "Average orders by hour (Weekday vs Weekend)",
                "orders_by_hour_daytype.sql",
                "line",
                4,
                0,
                size_x=24,
                size_y=7,
                settings=xy_settings(["hour_local", "day_type"], ["average_orders"]),
                description="Compares Weekday vs Weekend hourly averages normalized by day count.",
            ),
            CardSpec(
                "Peak-hour load per branch",
                "peak_hour_load.sql",
                "table",
                11,
                0,
                size_x=13,
                size_y=9,
                settings={"column_settings": {'["name","p95_hourly"]': {"show_mini_bar": True}}},
            ),
            CardSpec(
                "Branch reporting coverage (90%–100%)",
                "branch_reporting_coverage.sql",
                "line",
                11,
                13,
                size_x=11,
                size_y=9,
                settings={
                    **xy_settings(
                        ["order_date"],
                        ["coverage"],
                        percent_settings("coverage", y_min=0.9, y_max=1.0),
                    ),
                    "graph.show_goal": True,
                    "graph.goal_value": 1.0,
                    "graph.goal_label": "100% SLA",
                },
                description="Focused 90%–100% SLA scale with a 100% reference goal line.",
            ),
        ),
    ),
    PageSpec(
        name="Menu",
        folder="menu",
        description=(
            "Item KPIs, Top-10 horizontal rankings, and consolidated margin & share breakdown."
        ),
        cards=(
            CardSpec("Total quantity sold", "kpi_item_quantity.sql", "scalar", 0, 0, 6, 4),
            CardSpec(
                "Total item sales",
                "kpi_item_sales.sql",
                "scalar",
                0,
                6,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("total_item_sales"),
            ),
            CardSpec(
                "Weighted gross margin %",
                "kpi_gross_margin_pct.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("weighted_gross_margin_pct"),
            ),
            CardSpec("Active menu items", "kpi_active_items.sql", "scalar", 0, 18, 6, 4),
            CardSpec(
                "Top 10 items by sales amount",
                "top_items_sales_amount.sql",
                "row",
                4,
                0,
                size_x=12,
                size_y=8,
                settings=xy_settings(
                    ["item_name"],
                    ["line_amount"],
                    rupiah_axis_settings("line_amount", scale=1e-9, suffix=" B", decimals=2),
                ),
            ),
            CardSpec(
                "Top 10 items by quantity sold",
                "top_items_quantity.sql",
                "row",
                4,
                12,
                size_x=12,
                size_y=8,
                settings=xy_settings(
                    ["item_name"], ["quantity"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "Item gross margin %",
                "item_gross_margin_pct.sql",
                "row",
                12,
                0,
                size_x=24,
                size_y=8,
                settings=xy_settings(
                    ["item_name"], ["gross_margin_pct"], percent_settings("gross_margin_pct")
                ),
                description=(
                    "UNKNOWN is excluded because it has no unit cost (100% margin artefact)."
                ),
            ),
            CardSpec(
                "Item gross margin",
                "item_gross_margin.sql",
                "table",
                20,
                0,
                size_x=24,
                size_y=11,
                settings={
                    "column_settings": {
                        **rupiah_table_settings(
                            "line_amount", "line_cogs", "gross_margin", mini_bar_col="gross_margin"
                        )["column_settings"],
                        '["name","sales_share"]': {"number_style": "percent", "decimals": 1},
                    }
                },
                description=(
                    "Consolidated menu table with sales share and gross margin (UNKNOWN excluded)."
                ),
            ),
        ),
    ),
    PageSpec(
        name="Promo",
        folder="promo",
        description=(
            "Promotional KPIs, discount rates (excluding NONE), AOV table, and diverging AOV lift."
        ),
        cards=(
            CardSpec("Promo orders", "kpi_promo_orders.sql", "scalar", 0, 0, 6, 4),
            CardSpec(
                "Total discount amount",
                "kpi_promo_discount.sql",
                "scalar",
                0,
                6,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("total_discount_amount"),
            ),
            CardSpec(
                "Overall discount rate",
                "kpi_promo_discount_rate.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("overall_discount_rate"),
            ),
            CardSpec(
                "Promo average order value",
                "kpi_promo_aov.sql",
                "scalar",
                0,
                18,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("promo_aov"),
            ),
            CardSpec(
                "Discount rate by promo",
                "discount_rate_by_promo.sql",
                "row",
                4,
                0,
                size_x=12,
                size_y=8,
                settings=xy_settings(
                    ["promo_name"], ["discount_rate"], percent_settings("discount_rate")
                ),
            ),
            CardSpec(
                "Promo AOV",
                "promo_aov.sql",
                "table",
                4,
                12,
                size_x=12,
                size_y=8,
                settings=rupiah_table_settings("aov", "aov_without_promo", mini_bar_col="aov"),
            ),
            CardSpec(
                "Promo AOV lift",
                "promo_aov_lift.sql",
                "bar",
                12,
                0,
                size_x=24,
                size_y=7,
                settings=diverging_lift_settings(),
            ),
        ),
    ),
)


def load_dotenv(path: Path = Path(".env")) -> dict[str, str]:
    """Read simple KEY=VALUE lines so the script works from a plain shell."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


class Metabase:
    """Minimal REST client with a session token."""

    def __init__(self, base_url: str = BASE_URL) -> None:
        self.base_url = base_url.rstrip("/")
        self.session_id: str | None = None

    def request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        url = f"{self.base_url}/api{path}"
        data = json.dumps(payload).encode() if payload is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Content-Type", "application/json")
        if self.session_id:
            request.add_header("X-Metabase-Session", self.session_id)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = response.read().decode()
                return response.status, json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            body = error.read().decode()
            raise RuntimeError(f"{method} {path} -> {error.code}: {body[:500]}") from error

    def wait_healthy(self, timeout_s: int = 300) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                status, body = self.request("GET", "/health")
                if status == 200 and body == {"status": "ok"}:
                    return
            except (urllib.error.URLError, RuntimeError, ConnectionError):
                pass
            time.sleep(3)
        raise RuntimeError(f"Metabase at {self.base_url} did not become healthy")

    def setup_token(self) -> str | None:
        _, properties = self.request("GET", "/session/properties")
        return properties.get("setup-token")

    def setup(self, token: str, email: str, password: str, site_name: str) -> None:
        self.request(
            "POST",
            "/setup",
            {
                "token": token,
                "user": {
                    "email": email,
                    "password": password,
                    "first_name": "JFF",
                    "last_name": "Admin",
                },
                "prefs": {"site_name": site_name},
            },
        )

    def login(self, email: str, password: str) -> None:
        _, body = self.request("POST", "/session", {"username": email, "password": password})
        self.session_id = body["id"]

    def search(self, model: str) -> list[dict[str, Any]]:
        """Every item of one model (card, dashboard) in the search index."""
        _, result = self.request("GET", f"/search?q=&models={model}&limit=200")
        return result.get("data", [])

    def database_id(self, name: str, create: dict[str, Any] | None) -> int:
        _, databases = self.request("GET", "/database")
        for database in databases.get("data", databases if isinstance(databases, list) else []):
            if database.get("name") == name:
                LOG.info("database %s already exists (id %s)", name, database["id"])
                return int(database["id"])
        if create is None:
            raise RuntimeError(f"database {name} does not exist and no definition was given")
        _, created = self.request("POST", "/database", create)
        LOG.info("database %s created (id %s)", name, created["id"])
        return int(created["id"])

    def ensure_card(self, name: str, definition: dict[str, Any]) -> int:
        """Create or update one card with all script-owned query, display, and axis settings."""
        for card in self.search("card"):
            if card.get("name") == name:
                owned: dict[str, Any] = {
                    key: definition[key]
                    for key in ("name", "description", "display", "dataset_query")
                    if key in definition
                }
                if definition.get("visualization_settings"):
                    owned["visualization_settings"] = definition["visualization_settings"]
                self.request("PUT", f"/card/{card['id']}", owned)
                LOG.info("card %s updated (id %s)", name, card["id"])
                return int(card["id"])
        _, created = self.request("POST", "/card", definition)
        LOG.info("card %s created (id %s)", name, created["id"])
        return int(created["id"])

    def ensure_dashboard(self, page: PageSpec) -> dict[str, Any]:
        for dashboard in self.search("dashboard"):
            if dashboard.get("name") == page.name:
                LOG.info("dashboard %s already exists (id %s)", page.name, dashboard["id"])
                return dashboard
        _, created = self.request(
            "POST", "/dashboard", {"name": page.name, "description": page.description}
        )
        LOG.info("dashboard %s created (id %s)", page.name, created["id"])
        return created


def archive_retired(client: Metabase) -> list[str]:
    """Archive cards created in earlier revisions that this layout no longer defines."""
    archived: list[str] = []
    for card in client.search("card"):
        if card.get("name") in RETIRED:
            client.request("PUT", f"/card/{card['id']}", {"archived": True})
            LOG.info("card %s archived (id %s)", card["name"], card["id"])
            archived.append(str(card["name"]))
    return archived


def orphan_cards(client: Metabase, database_id: int) -> list[str]:
    """Cards in the analytics database that neither a page nor `RETIRED` explains."""
    defined = {card.name for page in PAGES for card in page.cards}
    return sorted(
        str(card["name"])
        for card in client.search("card")
        if card.get("database_id") == database_id
        and card.get("name") not in defined
        and card.get("name") not in RETIRED
    )


def card_definition(
    page: PageSpec,
    card: CardSpec,
    database_id: int,
    *,
    sql_root: Path = DASHBOARD_HOME,
) -> dict[str, Any]:
    """The Metabase payload of one card with Year/Month template tags."""
    sql = (sql_root / page.folder / card.sql_file).read_text(encoding="utf-8")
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


def build_dashcards(
    page: PageSpec,
    card_ids: list[int],
    *,
    year_param_id: str = YEAR_PARAM_ID,
    month_param_id: str = MONTH_PARAM_ID,
) -> list[dict[str, Any]]:
    """Wire Year and Month dashboard parameters onto every card on a page."""
    return [
        {
            "id": -index,
            "card_id": card_id,
            "row": card.row,
            "col": card.col,
            "size_x": card.size_x,
            "size_y": card.size_y,
            "parameter_mappings": [
                {
                    "parameter_id": year_param_id,
                    "card_id": card_id,
                    "target": ["variable", ["template-tag", "year"]],
                },
                {
                    "parameter_id": month_param_id,
                    "card_id": card_id,
                    "target": ["variable", ["template-tag", "month"]],
                },
            ],
            "visualization_settings": {},
        }
        for index, (card, card_id) in enumerate(zip(page.cards, card_ids, strict=True), start=1)
    ]


def mart_table_exists(client: Metabase, database_id: int) -> bool:
    """True when the sales mart table exists in the target PostgreSQL database."""
    _, result = client.request(
        "POST",
        "/dataset",
        {
            "database": database_id,
            "type": "native",
            "native": {
                "query": f"select to_regclass('public.{MART_TABLE}') is not null",
                "template-tags": {},
            },
        },
    )
    if result.get("status") != "completed":
        raise RuntimeError(f"the mart check failed: {result.get('error') or result.get('status')}")
    rows = (result.get("data") or {}).get("rows") or []
    return bool(rows and rows[0] and rows[0][0])


@dataclass
class CardReport:
    """What the card run produced: how many were checked, returned rows, or failed."""

    checked: int = 0
    with_rows: int = 0
    problems: list[tuple[str, str]] = field(default_factory=list)


def verify_card(
    client: Metabase,
    name: str,
    card_id: int,
    *,
    year: int | None = None,
    month: int | None = None,
    year_param_id: str = YEAR_PARAM_ID,
    month_param_id: str = MONTH_PARAM_ID,
) -> tuple[int, str | None]:
    """Run one card query (optionally filtered by Year/Month); return (row count, error)."""
    params: list[dict[str, Any]] = []
    if year is not None:
        params.append(
            {
                "id": year_param_id,
                "type": "number/=",
                "target": ["variable", ["template-tag", "year"]],
                "value": [year],
            }
        )
    if month is not None:
        params.append(
            {
                "id": month_param_id,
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


def setup_pages(
    client: Metabase, database_id: int
) -> tuple[list[tuple[str, int, int]], CardReport]:
    """Create or update all 5 JFF pages and verify each card across filter modes."""
    pages: list[tuple[str, int, int]] = []
    report = CardReport()
    for page in PAGES:
        card_ids: list[int] = []
        for card in page.cards:
            card_id = client.ensure_card(card.name, card_definition(page, card, database_id))
            card_ids.append(card_id)
            rows_all, err_all = verify_card(client, card.name, card_id)
            rows_oct, err_oct = verify_card(client, card.name, card_id, year=2026, month=10)
            rows_nov, err_nov = verify_card(client, card.name, card_id, year=2026, month=11)
            report.checked += 1
            errs = [e for e in (err_all, err_oct, err_nov) if e]
            if errs:
                report.problems.append((card.name, "; ".join(errs)))
            elif rows_all and rows_oct and rows_nov:
                report.with_rows += 1
            else:
                report.problems.append(
                    (card.name, f"empty rows (all={rows_all}, oct={rows_oct}, nov={rows_nov})")
                )
        dashboard = client.ensure_dashboard(page)
        client.request(
            "PUT",
            f"/dashboard/{dashboard['id']}",
            {
                "description": page.description,
                "parameters": JFF_PARAMETERS,
                "dashcards": build_dashcards(page, card_ids),
            },
        )
        LOG.info("dashboard %s (id %s) has %d cards", page.name, dashboard["id"], len(card_ids))
        pages.append((page.name, int(dashboard["id"]), len(card_ids)))
    return pages, report


def main(dry_run: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    env = {**load_dotenv(), **os.environ}
    email = env["MB_ADMIN_EMAIL"]
    password = env["MB_ADMIN_PASSWORD"]
    site_name = env.get("MB_SITE_NAME", "Just Fast Food")

    client = Metabase()
    client.wait_healthy()
    if dry_run:
        LOG.info("healthy at %s, would set up %d pages", BASE_URL, len(PAGES))
        return 0

    token = client.setup_token()
    if token:
        client.setup(token, email, password, site_name)
        LOG.info("first-run setup finished for %s", email)
    client.login(email, password)

    database_id = client.database_id(
        DATABASE_NAME,
        {
            "engine": "postgres",
            "name": DATABASE_NAME,
            "details": {
                "host": "postgres",
                "port": 5432,
                "dbname": "analytics",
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
            f"the analytics table {MART_TABLE} does not exist in PostgreSQL: "
            "run the backfill first (python tools/run_backfill.py --from-date ... --to-date ...)"
        )
        return 1

    pages, report = setup_pages(client, database_id)
    archived = archive_retired(client)
    orphans = orphan_cards(client, database_id)
    for name, dashboard_id, cards in pages:
        print(f"{name}: {BASE_URL}/dashboard/{dashboard_id} ({cards} cards)")
    if archived:
        print(f"archived {len(archived)} replaced card(s): {', '.join(archived)}")
    for name in orphans:
        print(f"orphan card: {name}")
    for name, error in report.problems:
        print(f"card {name} failed: {error}")
    print(
        f"{report.checked} cards checked (all + 2026-10 + 2026-11), "
        f"{report.with_rows} returned rows in all 3 modes, "
        f"{len(report.problems)} failed, {len(orphans)} orphan"
    )
    return 1 if report.problems or orphans else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    sys.exit(main(parser.parse_args().dry_run))
