"""Tests for client.py helpers (offline — no network calls)."""

from __future__ import annotations

from anac_ocds.client import _filter_releases, _in_date_range

# ------------------------------------------------------------------
# _in_date_range
# ------------------------------------------------------------------


def test_in_date_range_within() -> None:
    assert _in_date_range("2024-06-15T12:00:00Z", "2024-01-01", "2024-12-31") is True


def test_in_date_range_on_start() -> None:
    assert _in_date_range("2024-01-01", "2024-01-01", "2024-12-31") is True


def test_in_date_range_on_end() -> None:
    assert _in_date_range("2024-12-31", "2024-01-01", "2024-12-31") is True


def test_in_date_range_before_start() -> None:
    assert _in_date_range("2023-12-31", "2024-01-01", "2024-12-31") is False


def test_in_date_range_after_end() -> None:
    assert _in_date_range("2025-01-01", "2024-01-01", "2024-12-31") is False


def test_in_date_range_empty_string() -> None:
    assert _in_date_range("", "2024-01-01", "2024-12-31") is False


# ------------------------------------------------------------------
# _filter_releases (buyer / supplier / year)
# ------------------------------------------------------------------

RELEASES = [
    {
        "date": "2024-03-01T00:00:00Z",
        "buyer": {"name": "Comune di Roma", "id": "001"},
        "parties": [],
        "awards": [{"suppliers": [{"name": "Alpha Costruzioni SRL"}]}],
    },
    {
        "date": "2023-07-15T00:00:00Z",
        "buyer": {"name": "ASL Napoli 1", "id": "002"},
        "parties": [],
        "awards": [{"suppliers": [{"name": "Beta Forniture SpA"}]}],
    },
    {
        "date": "2024-11-20T00:00:00Z",
        "buyer": {"name": "Comune di Milano", "id": "003"},
        "parties": [],
        "awards": [],
    },
]


def test_filter_by_buyer() -> None:
    result = _filter_releases(RELEASES, buyer="Comune di Roma", supplier=None, year=None)
    assert len(result) == 1
    assert result[0]["buyer"]["name"] == "Comune di Roma"


def test_filter_by_buyer_case_insensitive() -> None:
    result = _filter_releases(RELEASES, buyer="comune di roma", supplier=None, year=None)
    assert len(result) == 1


def test_filter_by_supplier() -> None:
    result = _filter_releases(RELEASES, buyer=None, supplier="alpha", year=None)
    assert len(result) == 1
    assert result[0]["buyer"]["name"] == "Comune di Roma"


def test_filter_by_year() -> None:
    result = _filter_releases(RELEASES, buyer=None, supplier=None, year=2024)
    assert len(result) == 2
    assert all(r["date"].startswith("2024") for r in result)


def test_filter_combined_buyer_and_year() -> None:
    result = _filter_releases(RELEASES, buyer="Comune", supplier=None, year=2024)
    assert len(result) == 2


def test_filter_no_match() -> None:
    result = _filter_releases(RELEASES, buyer="Nonexistent Ente", supplier=None, year=None)
    assert result == []


def test_filter_empty_list() -> None:
    assert _filter_releases([], buyer="Roma", supplier=None, year=None) == []
