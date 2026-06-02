"""Tests for the normalise module."""

import json
from pathlib import Path

import polars as pl
import pytest

from anac_ocds.normalise import releases_to_contracts

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample_releases() -> list[dict]:
    return json.loads((FIXTURES / "sample_release.json").read_text())


def test_returns_dataframe(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert isinstance(df, pl.DataFrame)


def test_row_count(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert len(df) == 3  # one contract per release in the fixture


def test_expected_columns(sample_releases):
    df = releases_to_contracts(sample_releases)
    required = {
        "ocid", "cig", "buyer_name", "buyer_id",
        "supplier_name", "supplier_id", "tender_title",
        "procurement_method", "num_tenderers",
        "award_date", "contract_value", "currency",
        "start_date", "end_date", "cpv_codes",
    }
    assert required.issubset(set(df.columns))


def test_buyer_extraction(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert df["buyer_name"][0] == "Comune di Roma"
    assert df["buyer_id"][0] == "00123456789"


def test_supplier_extraction(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert df["supplier_name"][0] == "Forniture SpA"


def test_cig_from_tender_id(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert df["cig"][0] == "ABC123456"


def test_contract_value(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert df["contract_value"][0] == pytest.approx(45000.0)


def test_cpv_codes(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert "30192000" in df["cpv_codes"][0]


def test_empty_input():
    df = releases_to_contracts([])
    assert isinstance(df, pl.DataFrame)
    assert len(df) == 0


def test_procurement_method(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert df["procurement_method"][0] == "direct"


def test_num_tenderers(sample_releases):
    df = releases_to_contracts(sample_releases)
    assert df["num_tenderers"][2] == 3
