"""Unit and bronze-integration tests for the Olist public dataset adapter."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from pipelines import check_bronze, ingest_bronze
from pipelines.adapters.olist_to_raw import DEFAULT_OPEN_DATE, convert_olist_to_raw


def _write_fixture_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _make_olist_fixture(src: Path) -> None:
    _write_fixture_csv(
        src / "olist_sellers_dataset.csv",
        ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
        [["s1", "01000", "sao paulo", "SP"]],
    )
    _write_fixture_csv(
        src / "olist_products_dataset.csv",
        [
            "product_id",
            "product_category_name",
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        ],
        [["p1", "beleza_saude", "10", "20", "1", "100", "10", "10", "10"]],
    )
    _write_fixture_csv(
        src / "product_category_name_translation.csv",
        ["product_category_name", "product_category_name_english"],
        [["beleza_saude", "health_beauty"]],
    )
    _write_fixture_csv(
        src / "olist_orders_dataset.csv",
        [
            "order_id",
            "customer_id",
            "order_status",
            "order_purchase_timestamp",
            "order_approved_at",
            "order_delivered_carrier_date",
            "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
        [
            # Delivered, approved same day
            ["o1", "c1", "delivered", "2018-04-01 10:00:00", "2018-04-01 10:15:00", "", "", ""],
            # Delivered, approved next day -> placed in 2018-04-02 file (late arrival)
            ["o2", "c2", "delivered", "2018-04-01 23:30:00", "2018-04-02 01:10:00", "", "", ""],
            # Canceled on D+1 -> emits refund row in order_changes on 2018-04-02
            ["o3", "c3", "canceled", "2018-04-01 12:00:00", "2018-04-02 09:00:00", "", "", ""],
            # Unavailable, 0 items -> branch 0 fallback, cancelled
            ["o4", "c4", "unavailable", "2018-04-02 14:00:00", "2018-04-02 14:05:00", "", "", ""],
        ],
    )
    _write_fixture_csv(
        src / "olist_order_items_dataset.csv",
        [
            "order_id",
            "order_item_id",
            "product_id",
            "seller_id",
            "shipping_limit_date",
            "price",
            "freight_value",
        ],
        [
            ["o1", "1", "p1", "s1", "2018-04-05 00:00:00", "50.00", "10.00"],
            ["o2", "1", "p1", "s1", "2018-04-05 00:00:00", "25.50", "5.00"],
            ["o3", "1", "p1", "s1", "2018-04-05 00:00:00", "30.00", "5.00"],
        ],
    )
    _write_fixture_csv(
        src / "olist_order_payments_dataset.csv",
        [
            "order_id",
            "payment_sequential",
            "payment_type",
            "payment_installments",
            "payment_value",
        ],
        [
            ["o1", "1", "credit_card", "1", "60.00"],
            ["o2", "1", "boleto", "1", "30.50"],
            ["o3", "1", "voucher", "1", "35.00"],
            ["o4", "1", "not_defined", "1", "0.00"],
        ],
    )


def test_convert_olist_to_raw_and_bronze_ingest(tmp_path: Path) -> None:
    src = tmp_path / "olist_src"
    raw = tmp_path / "raw"
    lake = tmp_path / "lake"
    _make_olist_fixture(src)

    summary = convert_olist_to_raw(src, raw, start_date="2018-04-01", end_date="2018-04-02")

    assert summary["days"] == 2
    assert summary["orders_written"] == 4
    assert summary["order_items_written"] == 3
    assert summary["order_changes_written"] == 1
    assert summary["late_arrival_orders"] == 2
    assert summary["canceled_refunds"] == 1
    assert summary["unavailable_cancelled"] == 1
    assert summary["itemless_orders"] == 1
    assert summary["payment_unknown_or_empty"] == 1
    assert summary["gross_mismatch_candidates"] == 3

    dims = ingest_bronze.ingest_dimensions(raw_root=raw.as_posix(), lake_root=lake.as_posix())
    assert dims["branches"] == 2
    assert dims["channels"] == 1
    assert dims["menu_items"] == 1
    assert dims["promos"] == 0

    for ds in ("2018-04-01", "2018-04-02"):
        manifest = json.loads(
            (raw / "_manifests" / f"dt={ds}" / "manifest.json").read_text(encoding="utf-8")
        )
        ingest_bronze.ingest_day(ds, raw_root=raw.as_posix(), lake_root=lake.as_posix())
        report = check_bronze.check_day(
            ds,
            raw_root=raw.as_posix(),
            lake_root=lake.as_posix(),
            expected_rows=manifest["rows"],
        )
        assert report["orders"]["csv"] == report["orders"]["parquet"] == manifest["rows"]["orders"]
        assert (
            report["order_items"]["csv"]
            == report["order_items"]["parquet"]
            == manifest["rows"]["order_items"]
        )
        assert (
            report["order_changes"]["csv"]
            == report["order_changes"]["parquet"]
            == manifest["rows"]["order_changes"]
        )


def test_convert_olist_stable_open_date(tmp_path: Path) -> None:
    src = tmp_path / "olist_src"
    raw_default = tmp_path / "raw_default"
    raw_custom = tmp_path / "raw_custom"
    _make_olist_fixture(src)

    convert_olist_to_raw(src, raw_default, start_date="2018-05-01", end_date="2018-05-02")
    with (raw_default / "dimensions" / "branches.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows and all(r["open_date"] == DEFAULT_OPEN_DATE for r in rows)

    convert_olist_to_raw(
        src,
        raw_custom,
        start_date="2018-05-01",
        end_date="2018-05-02",
        open_date="2017-01-01",
    )
    with (raw_custom / "dimensions" / "branches.csv").open(encoding="utf-8") as handle:
        custom_rows = list(csv.DictReader(handle))
    assert custom_rows and all(r["open_date"] == "2017-01-01" for r in custom_rows)
