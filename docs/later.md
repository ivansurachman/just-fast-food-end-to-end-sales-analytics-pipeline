# Later list

Ideas that do not serve the next checkpoint. Add new ones here instead of building them.

Iceberg, ClickHouse, monitoring tooling, Telegram alerting, platform settlement as a second source, dynamic branches,
TikTok voucher, customer dimension, Metabase as code, full-year scale test, generator DAG (`simulate_source`),
dynamic affected-date detection, Postgres table partitioning.

Global `Year` and `Month` Metabase filters are now live across all 9 dashboards, and JFF cards uniformly
filter `order_date >= date '2026-10-01'`. Adding an optional free-form date-range picker remains an open
enhancement if arbitrary multi-day custom slices are needed later.

`docs/er_diagram.dot` is maintained by hand. Generating it from the dbt manifest (tables, columns, keys)
would make it impossible to drift, and would say so when a model changes without the diagram.
