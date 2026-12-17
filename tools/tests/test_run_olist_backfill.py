"""Unit tests for tools.run_olist_backfill (no containers or network required)."""

from __future__ import annotations

import pytest

from tools import run_olist_backfill as runner


def test_expand_dates_inclusive() -> None:
    assert runner.expand_dates("2018-05-01", "2018-05-03") == [
        "2018-05-01",
        "2018-05-02",
        "2018-05-03",
    ]


def test_expand_dates_rejects_inverted_range() -> None:
    with pytest.raises(ValueError, match="precedes"):
        runner.expand_dates("2018-05-10", "2018-05-01")


def test_anchor_dates_cover_full_window() -> None:
    anchors = runner.anchor_dates("2018-05-01", "2018-05-31", lookback_days=10)
    assert anchors == ["2018-05-01", "2018-05-12", "2018-05-23", "2018-05-31"]


def test_anchor_dates_single_day() -> None:
    assert runner.anchor_dates("2018-05-01", "2018-05-01", lookback_days=10) == ["2018-05-01"]


def test_compose_exec_cmd_includes_project_and_sorted_env() -> None:
    cmd = runner.compose_exec_cmd(
        "jff",
        "airflow-scheduler",
        "python",
        "-V",
        env={"Z_VAR": "2", "A_VAR": "1"},
    )
    assert cmd == [
        "podman",
        "compose",
        "-p",
        "jff",
        "exec",
        "-T",
        "-e",
        "A_VAR=1",
        "-e",
        "Z_VAR=2",
        "airflow-scheduler",
        "python",
        "-V",
    ]


def test_dry_run_exits_zero_without_running_subprocesses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rc = runner.main(["--from-date", "2018-05-01", "--to-date", "2018-05-05", "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "[dry-run]" in out
    assert "2018-05-01..2018-05-05" in out
    assert "analytics_public" in out
