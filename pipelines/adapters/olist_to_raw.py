"""Convert the public Olist Brazilian E-Commerce CSVs into the JFF daily raw CSV contract.

Downloads (if requested) the six official Olist CSV files and maps them into daily partitions
`<out>/<entity>/dt=YYYY-MM-DD/<entity>.csv`, static `dimensions/*.csv`, and `_manifests/dt=...`
so the existing `ingest_bronze -> check_bronze -> dbt -> load_marts -> publish_parquet` pipeline
can run end-to-end on real public data without modifying `generator/` or core SQL models.
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final

LOG = logging.getLogger(__name__)

DEFAULT_OPEN_DATE: Final = "2016-09-01"
OLIST_BASE_URL: Final = "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets"
OLIST_FILES: Final = (
    "olist_orders_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
)

ORDERS_HEADER: Final = (
    "order_id",
    "branch_id",
    "channel_id",
    "order_ts",
    "status",
    "gross_amount",
    "discount_amount",
    "promo_id",
    "total_amount",
    "platform_commission_amount",
    "payment_method",
    "platform_order_ref",
)
ORDER_ITEMS_HEADER: Final = (
    "order_id",
    "line_no",
    "menu_item_id",
    "quantity",
    "unit_price",
    "line_amount",
)
ORDER_CHANGES_HEADER: Final = (
    "change_id",
    "order_id",
    "previous_status",
    "new_status",
    "changed_at",
)
BRANCHES_HEADER: Final = (
    "branch_id",
    "branch_code",
    "branch_name",
    "city",
    "region",
    "timezone",
    "outlet_type",
    "size_tier",
    "open_date",
)
CHANNELS_HEADER: Final = (
    "channel_id",
    "order_origin",
    "platform",
    "service_type",
    "commission_rate",
)
MENU_ITEMS_HEADER: Final = (
    "menu_item_id",
    "item_name",
    "category",
    "unit_price",
    "unit_cost",
    "is_active",
)
PROMOS_HEADER: Final = (
    "promo_id",
    "promo_name",
    "discount_type",
    "discount_value",
    "min_order_amount",
    "max_discount_amount",
    "valid_from",
    "valid_to",
    "channel_scope",
    "weekday_scope",
)


@dataclass(frozen=True)
class OlistDims:
    """Mapped static dimension lookup tables from Olist sellers and products."""

    seller_to_branch_id: dict[str, int]
    branch_rows: list[tuple[object, ...]]
    menu_rows: list[tuple[object, ...]]
    channel_rows: list[tuple[object, ...]]


def download_olist(dest_dir: Path, *, overwrite: bool = False) -> list[Path]:
    """Download the six official Olist CSV files into `dest_dir`."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for filename in OLIST_FILES:
        target = dest_dir / filename
        if overwrite or not target.is_file():
            url = f"{OLIST_BASE_URL}/{filename}"
            LOG.info("downloading %s -> %s", url, target)
            urllib.request.urlretrieve(url, target)
        paths.append(target)
    return paths


def _brl_to_centavos(raw_value: str) -> int:
    """Convert a decimal BRL string (e.g. '58.90') to integer centavos."""
    cleaned = raw_value.strip()
    if not cleaned:
        return 0
    return int(round(Decimal(cleaned) * 100))


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, header: tuple[str, ...], rows: list[tuple[object, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _build_dimensions(src_dir: Path, open_date: str = DEFAULT_OPEN_DATE) -> OlistDims:
    """Build branches (sellers + fallback 0), channels, and menu_items (products)."""
    sellers = sorted(
        _read_csv_rows(src_dir / "olist_sellers_dataset.csv"), key=lambda r: r["seller_id"]
    )
    seller_to_branch_id: dict[str, int] = {}
    branch_rows: list[tuple[object, ...]] = [
        (
            0,
            "OL0000",
            "Olist Unassigned Seller",
            "sao paulo",
            "SP",
            "America/Sao_Paulo",
            "marketplace",
            "small",
            open_date,
        )
    ]
    for idx, row in enumerate(sellers, start=1):
        sid = row["seller_id"].strip()
        seller_to_branch_id[sid] = idx
        city = (row.get("seller_city") or "unknown").strip()
        state = (row.get("seller_state") or "UNK").strip()
        branch_rows.append(
            (
                idx,
                f"OL{idx:04d}",
                f"Seller {city} ({state}) #{idx}",
                city,
                state,
                "America/Sao_Paulo",
                "marketplace",
                "medium",
                open_date,
            )
        )

    translations = {
        r["product_category_name"].strip(): r["product_category_name_english"].strip()
        for r in _read_csv_rows(src_dir / "product_category_name_translation.csv")
        if r.get("product_category_name")
    }
    products = sorted(
        _read_csv_rows(src_dir / "olist_products_dataset.csv"), key=lambda r: r["product_id"]
    )
    menu_rows: list[tuple[object, ...]] = []
    for row in products:
        pid = row["product_id"].strip()
        pt_cat = (row.get("product_category_name") or "").strip()
        en_cat = translations.get(pt_cat, pt_cat or "uncategorized")
        menu_rows.append((pid, f"{en_cat} ({pid[:8]})", en_cat, 0, 0, "True"))

    channel_rows: list[tuple[object, ...]] = [
        ("olist_marketplace", "online", "olist", "delivery", "0.0")
    ]
    return OlistDims(
        seller_to_branch_id=seller_to_branch_id,
        branch_rows=branch_rows,
        menu_rows=menu_rows,
        channel_rows=channel_rows,
    )


def _load_items_and_payments(
    src_dir: Path, order_ids: set[str]
) -> tuple[dict[str, list[dict[str, str]]], dict[str, list[dict[str, str]]]]:
    items_by_order: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in _read_csv_rows(src_dir / "olist_order_items_dataset.csv"):
        oid = row["order_id"].strip()
        if oid in order_ids:
            items_by_order[oid].append(row)

    payments_by_order: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in _read_csv_rows(src_dir / "olist_order_payments_dataset.csv"):
        oid = row["order_id"].strip()
        if oid in order_ids:
            payments_by_order[oid].append(row)
    return items_by_order, payments_by_order


def _date_range(start: date, end: date) -> list[date]:
    days: list[date] = []
    cur = start
    while cur <= end:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def _pick_file_date(purchase_dt: date, approved_raw: str, end_dt: date) -> tuple[date, bool]:
    """Place orders approved on D+1 into the next day's file when inside the window."""
    if not approved_raw:
        return purchase_dt, False
    approved_dt = datetime.fromisoformat(approved_raw).date()
    if (
        approved_dt > purchase_dt
        and approved_dt <= purchase_dt + timedelta(days=1)
        and approved_dt <= end_dt
    ):
        return approved_dt, True
    return purchase_dt, False


def _pick_refund_change(
    order_id: str, purchase_ts: str, approved_raw: str, purchase_dt: date, end_dt: date
) -> tuple[date, tuple[object, ...]]:
    """Emit a refund event in order_changes for canceled orders within the window."""
    if approved_raw:
        approved_dt = datetime.fromisoformat(approved_raw).date()
        if purchase_dt <= approved_dt <= end_dt and (approved_dt - purchase_dt).days <= 10:
            changed_at = approved_raw if approved_raw >= purchase_ts else purchase_ts
            return approved_dt, (f"{order_id}-RF", order_id, "completed", "refunded", changed_at)
    return purchase_dt, (f"{order_id}-RF", order_id, "completed", "refunded", purchase_ts)


def convert_olist_to_raw(
    src_dir: Path,
    out_dir: Path,
    *,
    start_date: str,
    end_date: str,
    open_date: str = DEFAULT_OPEN_DATE,
) -> dict[str, object]:
    """Convert Olist CSVs in `[start_date, end_date]` into JFF daily raw CSVs + manifests."""
    start_dt = date.fromisoformat(start_date)
    end_dt = date.fromisoformat(end_date)
    if end_dt < start_dt:
        raise ValueError(f"end_date {end_date} precedes start_date {start_date}")

    dims = _build_dimensions(src_dir, open_date=open_date)
    dim_dir = out_dir / "dimensions"
    _write_csv(dim_dir / "branches.csv", BRANCHES_HEADER, dims.branch_rows)
    _write_csv(dim_dir / "channels.csv", CHANNELS_HEADER, dims.channel_rows)
    _write_csv(dim_dir / "menu_items.csv", MENU_ITEMS_HEADER, dims.menu_rows)
    _write_csv(dim_dir / "promos.csv", PROMOS_HEADER, [])

    selected_orders: dict[str, dict[str, str]] = {}
    for row in _read_csv_rows(src_dir / "olist_orders_dataset.csv"):
        purchase_ts = row["order_purchase_timestamp"].strip()
        if start_date <= purchase_ts[:10] <= end_date:
            selected_orders[row["order_id"].strip()] = row

    items_by_order, payments_by_order = _load_items_and_payments(src_dir, set(selected_orders))

    daily_orders: dict[date, list[tuple[object, ...]]] = defaultdict(list)
    daily_items: dict[date, list[tuple[object, ...]]] = defaultdict(list)
    daily_changes: dict[date, list[tuple[object, ...]]] = defaultdict(list)

    stats = {
        "orders_selected": len(selected_orders),
        "late_arrival_orders": 0,
        "canceled_refunds": 0,
        "unavailable_cancelled": 0,
        "itemless_orders": 0,
        "payment_unknown_or_empty": 0,
        "gross_mismatch_candidates": 0,
    }

    for oid in sorted(selected_orders):
        row = selected_orders[oid]
        purchase_ts = row["order_purchase_timestamp"].strip()
        purchase_dt = date.fromisoformat(purchase_ts[:10])
        approved_raw = (row.get("order_approved_at") or "").strip()
        raw_status = row["order_status"].strip()

        file_dt, is_late = _pick_file_date(purchase_dt, approved_raw, end_dt)
        if is_late:
            stats["late_arrival_orders"] += 1

        order_items = sorted(items_by_order.get(oid, []), key=lambda it: int(it["order_item_id"]))
        if not order_items:
            stats["itemless_orders"] += 1

        branch_id = (
            dims.seller_to_branch_id.get(order_items[0]["seller_id"].strip(), 0)
            if order_items
            else 0
        )

        item_sum_centavos = 0
        for item in order_items:
            price_c = _brl_to_centavos(item["price"])
            item_sum_centavos += price_c
            daily_items[file_dt].append(
                (
                    oid,
                    int(item["order_item_id"]),
                    item["product_id"].strip(),
                    1,
                    price_c,
                    price_c,
                )
            )

        payments = sorted(
            payments_by_order.get(oid, []), key=lambda p: int(p["payment_sequential"])
        )
        pay_sum_centavos = sum(_brl_to_centavos(p["payment_value"]) for p in payments)
        payment_method = (payments[0].get("payment_type") or "").strip() if payments else ""
        if not payment_method or payment_method == "not_defined":
            stats["payment_unknown_or_empty"] += 1

        gross_raw = pay_sum_centavos if payments else item_sum_centavos
        if order_items and gross_raw != item_sum_centavos:
            stats["gross_mismatch_candidates"] += 1

        if raw_status == "canceled":
            initial_status = "completed"
            change_dt, change_row = _pick_refund_change(
                oid, purchase_ts, approved_raw, purchase_dt, end_dt
            )
            daily_changes[change_dt].append(change_row)
            stats["canceled_refunds"] += 1
        elif raw_status == "unavailable":
            initial_status = "cancelled"
            stats["unavailable_cancelled"] += 1
        else:
            initial_status = "completed"

        daily_orders[file_dt].append(
            (
                oid,
                branch_id,
                "olist_marketplace",
                purchase_ts,
                initial_status,
                gross_raw,
                0,
                "",
                gross_raw,
                0,
                payment_method,
                f"OL-{oid[:8]}",
            )
        )

    days = _date_range(start_dt, end_dt)
    for day in days:
        ds = day.isoformat()
        o_rows = daily_orders.get(day, [])
        i_rows = daily_items.get(day, [])
        c_rows = daily_changes.get(day, [])
        _write_csv(out_dir / "orders" / f"dt={ds}" / "orders.csv", ORDERS_HEADER, o_rows)
        _write_csv(
            out_dir / "order_items" / f"dt={ds}" / "order_items.csv", ORDER_ITEMS_HEADER, i_rows
        )
        _write_csv(
            out_dir / "order_changes" / f"dt={ds}" / "order_changes.csv",
            ORDER_CHANGES_HEADER,
            c_rows,
        )
        manifest = {
            "date": ds,
            "source": "olist-brazilian-ecommerce",
            "expected_branches": len(dims.branch_rows),
            "rows": {
                "orders": len(o_rows),
                "order_items": len(i_rows),
                "order_changes": len(c_rows),
            },
        }
        manifest_path = out_dir / "_manifests" / f"dt={ds}" / "manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    return {
        "start_date": start_date,
        "end_date": end_date,
        "days": len(days),
        "branches": len(dims.branch_rows),
        "menu_items": len(dims.menu_rows),
        "channels": len(dims.channel_rows),
        "orders_written": sum(len(v) for v in daily_orders.values()),
        "order_items_written": sum(len(v) for v in daily_items.values()),
        "order_changes_written": sum(len(v) for v in daily_changes.values()),
        **stats,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI: download Olist CSVs and convert a date window to the JFF raw CSV layout."""
    parser = argparse.ArgumentParser(description="Convert Olist dataset into JFF raw CSV layout.")
    parser.add_argument("--src", type=Path, required=True, help="Directory holding Olist CSVs")
    parser.add_argument("--out", type=Path, required=True, help="Target raw directory")
    parser.add_argument("--start", required=True, help="Start date, YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="End date, YYYY-MM-DD")
    parser.add_argument(
        "--open-date",
        default=DEFAULT_OPEN_DATE,
        help=f"Branch open_date for Olist sellers (default: {DEFAULT_OPEN_DATE})",
    )
    parser.add_argument(
        "--download", action="store_true", help="Download missing Olist CSVs before converting"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.download:
        download_olist(args.src)
    summary = convert_olist_to_raw(
        args.src,
        args.out,
        start_date=args.start,
        end_date=args.end,
        open_date=args.open_date,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
