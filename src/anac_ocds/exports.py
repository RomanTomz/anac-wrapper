"""Export polars DataFrames to various formats."""

from __future__ import annotations

from pathlib import Path

import polars as pl


def to_csv(df: pl.DataFrame, path: str | Path) -> Path:
    """Write DataFrame to CSV and return the path."""
    out = Path(path)
    df.write_csv(out)
    return out


def to_parquet(df: pl.DataFrame, path: str | Path) -> Path:
    """Write DataFrame to Parquet and return the path."""
    out = Path(path)
    df.write_parquet(out)
    return out


def to_excel(df: pl.DataFrame, path: str | Path) -> Path:
    """Write DataFrame to Excel (.xlsx) and return the path.

    Requires the 'xlsx2csv' or 'openpyxl' extras. Install with:
        uv add openpyxl
    """
    out = Path(path)
    df.write_excel(out)
    return out


def to_bytes_csv(df: pl.DataFrame) -> bytes:
    """Return DataFrame serialised as CSV bytes (for Streamlit download buttons)."""
    return df.write_csv().encode("utf-8")


def to_bytes_parquet(df: pl.DataFrame) -> bytes:
    """Return DataFrame serialised as Parquet bytes (for Streamlit download buttons)."""
    import io

    buf = io.BytesIO()
    df.write_parquet(buf)
    return buf.getvalue()
