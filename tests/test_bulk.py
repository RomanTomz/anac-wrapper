"""Tests for the bulk download module (offline — no network calls)."""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

import polars as pl
import pytest

from anac_ocds.bulk import _is_stale, cache_status, search_awards

# ------------------------------------------------------------------
# Fixtures
# ------------------------------------------------------------------

AGG_ROWS = [
    {
        "cig": "AAA0000001",
        "data_aggiudicazione_definitiva": "2024-03-15",
        "esito": "AGGIUDICATA",
        "criterio_aggiudicazione": "MINOR PREZZO",
        "data_comunicazione_esito": "2024-03-16",
        "numero_offerte_ammesse": "3",
        "numero_offerte_escluse": "0",
        "importo_aggiudicazione": "50000.0",
        "ribasso_aggiudicazione": "5.0",
        "num_imprese_offerenti": "3",
        "flag_subappalto": "false",
        "id_aggiudicazione": "1001",
        "cod_esito": "1",
        "num_imprese_richiedenti": "",
        "asta_elettronica": "0",
        "num_imprese_invitate": "",
        "massimo_ribasso": "5.0",
        "minimo_ribasso": "1.0",
        "FLAG_SCOMPUTO": "0",
        "COD_PRESTAZIONI_COMPRESE": "1.0",
        "PRESTAZIONI_COMPRESE": "SOLA ESECUZIONE",
        "CIG_PROG_ESTERNA": "",
        "DATA_INCARICO_PROG": "",
        "DATA_CONS_PROG": "",
        "COD_MODO_RIAGGIUDICAZIONE": "",
        "MODO_RIAGGIUDICAZIONE": "",
        "FLAG_PROC_ACCELERATA": "0",
        "N_MANIF_INTERESSE": "",
    },
    {
        "cig": "BBB0000002",
        "data_aggiudicazione_definitiva": "2023-07-01",
        "esito": "AGGIUDICATA",
        "criterio_aggiudicazione": "MINOR PREZZO",
        "data_comunicazione_esito": "2023-07-02",
        "numero_offerte_ammesse": "1",
        "numero_offerte_escluse": "0",
        "importo_aggiudicazione": "200000.0",
        "ribasso_aggiudicazione": "0.0",
        "num_imprese_offerenti": "1",
        "flag_subappalto": "false",
        "id_aggiudicazione": "1002",
        "cod_esito": "1",
        "num_imprese_richiedenti": "",
        "asta_elettronica": "0",
        "num_imprese_invitate": "",
        "massimo_ribasso": "0.0",
        "minimo_ribasso": "0.0",
        "FLAG_SCOMPUTO": "0",
        "COD_PRESTAZIONI_COMPRESE": "",
        "PRESTAZIONI_COMPRESE": "",
        "CIG_PROG_ESTERNA": "",
        "DATA_INCARICO_PROG": "",
        "DATA_CONS_PROG": "",
        "COD_MODO_RIAGGIUDICAZIONE": "",
        "MODO_RIAGGIUDICAZIONE": "",
        "FLAG_PROC_ACCELERATA": "0",
        "N_MANIF_INTERESSE": "",
    },
]

AGD_ROWS = [
    {
        "cig": "AAA0000001",
        "ruolo": "OPERATORE ECONOMICO MONOSOGGETTIVO",
        "codice_fiscale": "01234567890",
        "denominazione": "ALPHA COSTRUZIONI SRL",
        "tipo_soggetto": "IMPRESA",
        "id_aggiudicazione": "1001",
    },
    {
        "cig": "BBB0000002",
        "ruolo": "MANDATARIA",
        "codice_fiscale": "09876543210",
        "denominazione": "BETA SERVIZI SPA",
        "tipo_soggetto": "IMPRESA",
        "id_aggiudicazione": "1002",
    },
]


def _make_csv(rows: list[dict], sep: str = ";") -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), delimiter=sep, quoting=csv.QUOTE_ALL)
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _make_zip(filename: str, content: bytes) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(filename, content)
    return buf.getvalue()


@pytest.fixture()
def fake_cache(tmp_path: Path) -> Path:
    """Write fixture CSVs directly to a temp cache dir, bypassing download."""
    (tmp_path / "aggiudicazioni.csv").write_bytes(_make_csv(AGG_ROWS))
    (tmp_path / "aggiudicatari.csv").write_bytes(_make_csv(AGD_ROWS))
    return tmp_path


# ------------------------------------------------------------------
# _is_stale
# ------------------------------------------------------------------


def test_is_stale_missing_file(tmp_path: Path) -> None:
    assert _is_stale(tmp_path / "nonexistent.csv") is True


def test_is_stale_fresh_file(tmp_path: Path) -> None:
    p = tmp_path / "fresh.csv"
    p.write_text("data")
    assert _is_stale(p, max_age_days=7) is False


# ------------------------------------------------------------------
# cache_status
# ------------------------------------------------------------------


def test_cache_status_not_cached(tmp_path: Path) -> None:
    status = cache_status(cache_dir=tmp_path)
    assert status["aggiudicazioni"] == "not cached"
    assert status["aggiudicatari"] == "not cached"


def test_cache_status_fresh(fake_cache: Path) -> None:
    status = cache_status(cache_dir=fake_cache)
    assert "fresh" in status["aggiudicazioni"]
    assert "fresh" in status["aggiudicatari"]


# ------------------------------------------------------------------
# search_awards (offline, using fake_cache)
# ------------------------------------------------------------------


def test_search_awards_no_filter(fake_cache: Path) -> None:
    df = search_awards(cache_dir=fake_cache)
    assert isinstance(df, pl.DataFrame)
    assert len(df) == 2


def test_search_awards_supplier_filter(fake_cache: Path) -> None:
    df = search_awards(supplier="alpha", cache_dir=fake_cache)
    assert len(df) == 1
    assert df["supplier_name"][0] == "ALPHA COSTRUZIONI SRL"


def test_search_awards_supplier_case_insensitive(fake_cache: Path) -> None:
    df = search_awards(supplier="ALPHA", cache_dir=fake_cache)
    assert len(df) == 1


def test_search_awards_year_filter(fake_cache: Path) -> None:
    df = search_awards(year=2024, cache_dir=fake_cache)
    assert len(df) == 1
    assert df["cig"][0] == "AAA0000001"


def test_search_awards_start_date(fake_cache: Path) -> None:
    df = search_awards(start_date="2024-01-01", cache_dir=fake_cache)
    assert len(df) == 1
    assert df["cig"][0] == "AAA0000001"


def test_search_awards_end_date(fake_cache: Path) -> None:
    df = search_awards(end_date="2023-12-31", cache_dir=fake_cache)
    assert len(df) == 1
    assert df["cig"][0] == "BBB0000002"


def test_search_awards_date_range(fake_cache: Path) -> None:
    df = search_awards(start_date="2024-01-01", end_date="2024-12-31", cache_dir=fake_cache)
    assert len(df) == 1
    assert df["cig"][0] == "AAA0000001"


def test_search_awards_year_ignored_when_dates_set(fake_cache: Path) -> None:
    # year=2023 with start/end spanning 2024 → date range wins
    df = search_awards(
        year=2023, start_date="2024-01-01", end_date="2024-12-31", cache_dir=fake_cache
    )
    assert len(df) == 1
    assert df["cig"][0] == "AAA0000001"


def test_search_awards_min_value(fake_cache: Path) -> None:
    df = search_awards(min_value=100_000, cache_dir=fake_cache)
    assert len(df) == 1
    assert df["award_amount"][0] == 200_000.0


def test_search_awards_max_value(fake_cache: Path) -> None:
    df = search_awards(max_value=100_000, cache_dir=fake_cache)
    assert len(df) == 1
    assert df["award_amount"][0] == 50_000.0


def test_search_awards_limit(fake_cache: Path) -> None:
    df = search_awards(limit=1, cache_dir=fake_cache)
    assert len(df) == 1


def test_search_awards_columns(fake_cache: Path) -> None:
    df = search_awards(cache_dir=fake_cache)
    expected = {"cig", "award_date", "award_amount", "num_bidders",
                "award_criteria", "supplier_name", "supplier_cf"}
    assert expected.issubset(set(df.columns))


def test_search_awards_no_match(fake_cache: Path) -> None:
    df = search_awards(supplier="nonexistent xyz", cache_dir=fake_cache)
    assert df.is_empty()
