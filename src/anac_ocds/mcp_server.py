"""MCP server exposing ANAC OCDS investigation tools.

Run with:
    uv run --extra mcp anac-ocds-mcp

The tools intentionally wrap the package's existing client, bulk search,
normalisation, and red-flag functions so MCP clients get the same behaviour as
Python users of :mod:`anac_ocds`.
"""

from __future__ import annotations

import json
from typing import Any

import polars as pl
from mcp.server.fastmcp import FastMCP

from anac_ocds import red_flags
from anac_ocds.bulk import cache_status, search_awards
from anac_ocds.client import Client
from anac_ocds.config import THRESHOLD_WINDOW_PCT, THRESHOLDS
from anac_ocds.normalise import releases_to_contracts

mcp = FastMCP("anac-ocds")


LIVE_SEARCH_WARNING = (
    "CIG and OCID searches are direct API lookups. Buyer, supplier, and year searches "
    "fetch a limited /releases batch and filter it in memory, so they are not guaranteed "
    "to cover the full ANAC database."
)

BULK_SEARCH_WARNING = (
    "Bulk award data is better for broad supplier/date/value searches, but it does not "
    "include buyer names. Use returned CIG values with search_contracts(cig=...) to fetch "
    "full OCDS details."
)

RED_FLAG_WARNING = (
    "Red-flag indicators are investigative leads only. They do not prove wrongdoing, "
    "corruption, or misconduct; verify findings against original tender documentation."
)


def _frame_payload(df: pl.DataFrame, *, limit: int | None = None) -> dict[str, Any]:
    """Return a JSON-serialisable payload for a Polars DataFrame."""
    truncated = limit is not None and df.height > limit
    out = df.head(limit) if limit is not None else df
    return {
        "count": df.height,
        "columns": df.columns,
        "truncated": truncated,
        "rows": out.to_dicts(),
    }


def _contracts_frame(contracts: list[dict[str, Any]]) -> pl.DataFrame:
    """Build a contracts DataFrame with a stable empty schema."""
    if contracts:
        return pl.from_dicts(contracts, infer_schema_length=len(contracts))
    return releases_to_contracts([])


@mcp.tool()
def get_release(ocid: str) -> dict[str, Any]:
    """Fetch all OCDS releases for an OCID."""
    with Client() as client:
        releases = client.get_release(ocid)
    return {
        "ocid": ocid,
        "release_count": len(releases),
        "releases": releases,
    }


@mcp.tool()
def search_contracts(
    buyer: str | None = None,
    supplier: str | None = None,
    cig: str | None = None,
    ocid: str | None = None,
    year: int | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Search ANAC OCDS releases by CIG, OCID, buyer, supplier, or year."""
    with Client() as client:
        releases = client.search_contracts(
            buyer=buyer,
            supplier=supplier,
            cig=cig,
            ocid=ocid,
            year=year,
            limit=limit,
        )
    return {
        "count": len(releases),
        "warning": LIVE_SEARCH_WARNING,
        "releases": releases,
    }


@mcp.tool()
def normalise_releases(releases: list[dict[str, Any]], row_limit: int = 500) -> dict[str, Any]:
    """Flatten raw OCDS releases into analyst-friendly contract rows."""
    df = releases_to_contracts(releases)
    return _frame_payload(df, limit=row_limit)


@mcp.tool()
def search_bulk_awards(
    supplier: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    year: int | None = None,
    min_value: float | None = None,
    max_value: float | None = None,
    limit: int = 500,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Search cached/downloaded ANAC bulk award data by supplier, date, and value."""
    df = search_awards(
        supplier=supplier,
        start_date=start_date,
        end_date=end_date,
        year=year,
        min_value=min_value,
        max_value=max_value,
        limit=limit,
        force_refresh=force_refresh,
    )
    payload = _frame_payload(df)
    payload.update({"warning": BULK_SEARCH_WARNING, "cache_status": cache_status()})
    return payload


@mcp.tool()
def run_red_flags(
    contracts: list[dict[str, Any]],
    min_awards: int = 5,
    threshold_window_pct: float = THRESHOLD_WINDOW_PCT,
    row_limit: int = 500,
) -> dict[str, Any]:
    """Run repeated-award, below-threshold, and single-bidder indicators."""
    df = _contracts_frame(contracts)

    repeated, repeated_explanation, repeated_caveats = red_flags.repeated_supplier_awards(
        df,
        min_awards=min_awards,
    )
    thresholds, thresholds_explanation, thresholds_caveats = red_flags.awards_below_threshold(
        df,
        window_pct=threshold_window_pct,
    )
    single_bidder, single_bidder_explanation, single_bidder_caveats = (
        red_flags.single_bidder_tenders(df)
    )

    return {
        "warning": RED_FLAG_WARNING,
        "repeated_supplier_awards": {
            **_frame_payload(repeated, limit=row_limit),
            "explanation": repeated_explanation,
            "caveats": repeated_caveats,
        },
        "awards_below_threshold": {
            **_frame_payload(thresholds, limit=row_limit),
            "explanation": thresholds_explanation,
            "caveats": thresholds_caveats,
        },
        "single_bidder_tenders": {
            **_frame_payload(single_bidder, limit=row_limit),
            "explanation": single_bidder_explanation,
            "caveats": single_bidder_caveats,
        },
    }


@mcp.resource("anac://limitations")
def limitations() -> str:
    """Key methodological limitations for ANAC MCP users."""
    return "\n".join([
        LIVE_SEARCH_WARNING,
        BULK_SEARCH_WARNING,
        RED_FLAG_WARNING,
        "Recent records may be partial or delayed depending on ANAC publication practices.",
    ])


@mcp.resource("anac://thresholds")
def thresholds() -> str:
    """Italian procurement thresholds used by the below-threshold indicator."""
    return json.dumps(THRESHOLDS, indent=2)


@mcp.resource("anac://cache-status")
def bulk_cache_status() -> str:
    """Return local bulk dataset cache status."""
    return json.dumps(cache_status(), indent=2)


def main() -> None:
    """Console entrypoint for the MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
