"""Download and search ANAC bulk open-data datasets.

ANAC publishes monthly CSV exports of all procurement records. These are larger
than the OCDS API allows but cover the full dataset. Limitation: buyer names are
not present in bulk data — use the OCDS API for full record detail.

Key datasets (semicolon-separated CSVs inside zip archives):
  aggiudicazioni  — CIG + award date + amount + bid counts
  aggiudicatari   — CIG + supplier name + supplier codice fiscale
"""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
import polars as pl

from anac_ocds.config import (
    BULK_CACHE_DIR,
    BULK_CACHE_MAX_AGE_DAYS,
    BULK_DATASETS,
    DEFAULT_HEADERS,
)


class BulkDownloadError(Exception):
    """Raised when a bulk dataset download fails."""


# ------------------------------------------------------------------
# Cache helpers
# ------------------------------------------------------------------


def _cache_dir() -> Path:
    d = Path(BULK_CACHE_DIR).expanduser()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _is_stale(path: Path, max_age_days: int = BULK_CACHE_MAX_AGE_DAYS) -> bool:
    if not path.exists():
        return True
    age_seconds = datetime.now(UTC).timestamp() - path.stat().st_mtime
    return age_seconds > max_age_days * 86_400


# ------------------------------------------------------------------
# Download
# ------------------------------------------------------------------


def _download_dataset(
    name: str,
    dest_dir: Path,
    force: bool = False,
    progress_callback=None,
) -> Path:
    """Download a named bulk dataset CSV to dest_dir; return the CSV path."""
    csv_path = dest_dir / f"{name}.csv"
    if not force and not _is_stale(csv_path):
        return csv_path

    url = BULK_DATASETS[name]
    try:
        with httpx.stream(
            "GET", url, headers=DEFAULT_HEADERS, timeout=600, follow_redirects=True
        ) as response:
            if response.status_code >= 400:
                raise BulkDownloadError(
                    f"HTTP {response.status_code} downloading {name} from {url}"
                )
            total = int(response.headers.get("content-length", 0))
            chunks = []
            downloaded = 0
            for chunk in response.iter_bytes(chunk_size=1_048_576):  # 1 MB chunks
                chunks.append(chunk)
                downloaded += len(chunk)
                if progress_callback and total:
                    progress_callback(downloaded / total)
            raw = b"".join(chunks)
    except httpx.TimeoutException as exc:
        raise BulkDownloadError(f"Timed out downloading {name}") from exc
    except httpx.HTTPError as exc:
        raise BulkDownloadError(f"Network error downloading {name}: {exc}") from exc

    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            csv_name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
            csv_path.write_bytes(zf.read(csv_name))
    except (zipfile.BadZipFile, StopIteration) as exc:
        raise BulkDownloadError(f"Could not extract CSV from {name} zip: {exc}") from exc

    return csv_path


def ensure_datasets(
    cache_dir: Path | str | None = None,
    force_refresh: bool = False,
    progress_callback=None,
) -> dict[str, Path]:
    """Download aggiudicazioni and aggiudicatari if not cached; return their paths.

    Args:
        cache_dir: Directory to cache downloaded files. Defaults to ~/.anac_ocds/cache.
        force_refresh: Re-download even if the local cache is fresh.
        progress_callback: Optional callable(fraction: float) called during download.
    """
    d = Path(cache_dir).expanduser() if cache_dir else _cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    return {
        name: _download_dataset(name, d, force=force_refresh, progress_callback=progress_callback)
        for name in ("aggiudicazioni", "aggiudicatari")
    }


# ------------------------------------------------------------------
# Search
# ------------------------------------------------------------------


def search_awards(
    supplier: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    year: int | None = None,
    min_value: float | None = None,
    max_value: float | None = None,
    limit: int = 500,
    cache_dir: Path | str | None = None,
    force_refresh: bool = False,
    progress_callback=None,
) -> pl.DataFrame:
    """Search bulk award data by supplier name, date range, and/or value range.

    Downloads (and caches) aggiudicazioni + aggiudicatari if not already cached,
    then joins them and returns matching rows.

    Returns a DataFrame with columns:
        cig, award_date, award_amount, num_bidders, award_criteria,
        supplier_name, supplier_cf

    Note: buyer names are not available in the bulk datasets.
    Pair this with ``Client.search_contracts(cig=...)`` to retrieve full OCDS detail.

    Args:
        supplier: Substring to match against supplier name (case-insensitive).
        start_date: Inclusive lower bound on award date, ISO format "YYYY-MM-DD".
        end_date: Inclusive upper bound on award date, ISO format "YYYY-MM-DD".
        year: Filter by award year (convenience shortcut; overridden by start/end_date).
        min_value: Minimum award amount (EUR).
        max_value: Maximum award amount (EUR).
        limit: Maximum rows to return.
        cache_dir: Local cache directory (default ~/.anac_ocds/cache).
        force_refresh: Re-download datasets even if cache is fresh.
        progress_callback: Optional callable(fraction: float) called during download.
    """
    paths = ensure_datasets(
        cache_dir=cache_dir, force_refresh=force_refresh, progress_callback=progress_callback
    )

    # Lazy scan — lets polars push filters down before reading everything
    adj = pl.scan_csv(
        paths["aggiudicazioni"],
        separator=";",
        infer_schema_length=0,  # all strings initially; we cast below
        ignore_errors=True,
    )
    agd = pl.scan_csv(
        paths["aggiudicatari"],
        separator=";",
        infer_schema_length=0,
        ignore_errors=True,
    )

    # Keep one supplier row per CIG: prefer sole operator or lead in a consortium
    agd = agd.filter(
        pl.col("ruolo").str.contains("(?i)monosoggett|mandatari")
        | pl.col("ruolo").is_null()
    ).unique(subset=["cig"], keep="first")

    if supplier:
        agd = agd.filter(
            pl.col("denominazione").str.to_lowercase().str.contains(supplier.lower())
        )

    # Use INNER join when supplier filter is active: only return CIGs with a matching supplier.
    # Use LEFT join otherwise: return all awards, even those without a matched awardee row.
    join_how = "inner" if supplier else "left"
    joined = (
        adj.join(
            agd.select(["cig", "codice_fiscale", "denominazione"]),
            on="cig",
            how=join_how,
        )
        .select([
            pl.col("cig"),
            pl.col("data_aggiudicazione_definitiva").alias("award_date"),
            pl.col("importo_aggiudicazione")
            .cast(pl.Float64, strict=False)
            .alias("award_amount"),
            pl.col("num_imprese_offerenti")
            .cast(pl.Int64, strict=False)
            .alias("num_bidders"),
            pl.col("criterio_aggiudicazione").alias("award_criteria"),
            pl.col("denominazione").alias("supplier_name"),
            pl.col("codice_fiscale").alias("supplier_cf"),
        ])
    )

    if start_date:
        joined = joined.filter(pl.col("award_date") >= start_date)
    if end_date:
        joined = joined.filter(pl.col("award_date") <= end_date)
    if year and not start_date and not end_date:
        joined = joined.filter(pl.col("award_date").str.starts_with(str(year)))

    if min_value is not None:
        joined = joined.filter(pl.col("award_amount") >= min_value)

    if max_value is not None:
        joined = joined.filter(pl.col("award_amount") <= max_value)

    return joined.limit(limit).collect()


def cache_status(cache_dir: Path | str | None = None) -> dict[str, str]:
    """Return the age and path of each cached dataset file.

    Returns a dict mapping dataset name to a human-readable status string.
    """
    d = Path(cache_dir).expanduser() if cache_dir else _cache_dir()
    status = {}
    for name in ("aggiudicazioni", "aggiudicatari"):
        path = d / f"{name}.csv"
        if not path.exists():
            status[name] = "not cached"
        else:
            age_hours = (
                datetime.now(UTC).timestamp() - path.stat().st_mtime
            ) / 3600
            size_mb = path.stat().st_size / 1_048_576
            stale = "⚠ stale" if _is_stale(path) else "fresh"
            status[name] = f"{stale} · {age_hours:.0f}h old · {size_mb:.0f} MB"
    return status
