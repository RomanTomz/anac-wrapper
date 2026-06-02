"""Tests for the red_flags module."""

import polars as pl
import pytest

from anac_ocds.red_flags import (
    awards_below_threshold,
    repeated_supplier_awards,
    single_bidder_tenders,
)


@pytest.fixture
def base_df() -> pl.DataFrame:
    """Synthetic contracts DataFrame for flag testing."""
    return pl.DataFrame(
        {
            "ocid": [f"ocds-{i}" for i in range(10)],
            "cig": [f"CIG{i:05d}" for i in range(10)],
            "buyer_name": (
                ["Comune di Roma"] * 6
                + ["ASL Napoli"] * 2
                + ["Regione Lazio"] * 2
            ),
            "supplier_name": (
                ["Forniture SpA"] * 6
                + ["MedTech Srl"] * 2
                + ["Costruzioni Srl", "Consulting Srl"]
            ),
            "contract_value": [
                45_000.0,   # below direct_award_goods_services (140k)
                126_500.0,  # 9.6% below 140k → should flag
                198_500.0,  # 10.2% below eu_goods_services_sub_central (221k) → just outside
                199_000.0,  # 9.95% below 221k → should flag
                500_000.0,
                300_000.0,
                140_500.0,  # just above direct award threshold
                50_000.0,
                4_900_000.0,  # within 10% of eu_works (5,538,000)
                200_000.0,
            ],
            "procurement_method": [
                "direct", "direct", "open", "open",
                "open", "restricted", "direct", "direct",
                "open", "open",
            ],
            "num_tenderers": [1, 1, 1, 3, 2, 1, None, 1, 4, 1],
            "award_date": ["2024-01-01"] * 10,
        }
    )


# ── repeated_supplier_awards ─────────────────────────────────────────────────

def test_repeated_awards_returns_tuple(base_df):
    result, explanation, caveats = repeated_supplier_awards(base_df, min_awards=3)
    assert isinstance(result, pl.DataFrame)
    assert isinstance(explanation, str)
    assert isinstance(caveats, str)


def test_repeated_awards_flags_correct_pair(base_df):
    result, _, _ = repeated_supplier_awards(base_df, min_awards=5)
    assert len(result) == 1
    assert result["buyer_name"][0] == "Comune di Roma"
    assert result["supplier_name"][0] == "Forniture SpA"
    assert result["award_count"][0] == 6


def test_repeated_awards_empty_when_threshold_too_high(base_df):
    result, _, _ = repeated_supplier_awards(base_df, min_awards=20)
    assert len(result) == 0


def test_repeated_awards_language_neutral(base_df):
    _, explanation, caveats = repeated_supplier_awards(base_df)
    # Must not make accusations; "not evidence of wrongdoing" is explicitly allowed
    for bad_phrase in ("this is corrupt", "this supplier is suspicious", "committed fraud"):
        assert bad_phrase not in explanation.lower()
        assert bad_phrase not in caveats.lower()
    assert "corrupt" not in explanation.lower()
    assert "suspicious" not in explanation.lower()


# ── awards_below_threshold ───────────────────────────────────────────────────

def test_threshold_flag_returns_tuple(base_df):
    result, explanation, caveats = awards_below_threshold(base_df)
    assert isinstance(result, pl.DataFrame)


def test_threshold_flags_value_below_140k(base_df):
    result, _, _ = awards_below_threshold(
        base_df,
        thresholds={"direct_award_goods_services": 140_000},
        window_pct=0.10,
    )
    flagged_values = result["contract_value"].to_list()
    # 126_500 is 9.6% below 140k → should be flagged
    assert 126_500.0 in flagged_values
    # 45_000 is way below (not within 10%) → not flagged
    assert 45_000.0 not in flagged_values


def test_threshold_includes_gap_pct_column(base_df):
    result, _, _ = awards_below_threshold(
        base_df, thresholds={"eu_goods_services_sub_central": 221_000}
    )
    assert "gap_pct" in result.columns


def test_threshold_language_neutral(base_df):
    _, explanation, caveats = awards_below_threshold(base_df)
    assert "corrupt" not in explanation.lower()
    assert "fraud" not in explanation.lower()
    # Caveats may include "not evidence of wrongdoing" — that's correct language
    assert "corrupt" not in caveats.lower()


def test_threshold_empty_on_no_matches(base_df):
    result, _, _ = awards_below_threshold(
        base_df,
        thresholds={"very_high": 1_000_000_000},
        window_pct=0.001,  # 0.1% window → nothing in range
    )
    assert len(result) == 0


# ── single_bidder_tenders ────────────────────────────────────────────────────

def test_single_bidder_returns_tuple(base_df):
    result, explanation, caveats = single_bidder_tenders(base_df)
    assert isinstance(result, pl.DataFrame)


def test_single_bidder_excludes_direct_awards(base_df):
    result, _, _ = single_bidder_tenders(base_df)
    # Direct award rows should not appear
    assert "direct" not in result["procurement_method"].to_list()


def test_single_bidder_includes_open_with_one_bidder(base_df):
    result, _, _ = single_bidder_tenders(base_df)
    methods = result["procurement_method"].to_list()
    assert "open" in methods or "restricted" in methods


def test_single_bidder_language_neutral(base_df):
    _, explanation, caveats = single_bidder_tenders(base_df)
    assert "corrupt" not in explanation.lower()
    assert "fraud" not in explanation.lower()
    # Caveats may include "not evidence of wrongdoing" — that's correct language
    assert "corrupt" not in caveats.lower()


# ── empty DataFrame handling ─────────────────────────────────────────────────

def test_all_flags_handle_empty_df():
    empty = pl.DataFrame(
        {"buyer_name": [], "supplier_name": [], "contract_value": [],
         "procurement_method": [], "num_tenderers": []}
    )
    for fn in (repeated_supplier_awards, awards_below_threshold, single_bidder_tenders):
        result, _, _ = fn(empty)
        assert isinstance(result, pl.DataFrame)
