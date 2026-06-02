"""Procurement pattern indicators for investigative analysis.

Every function returns (results_df, explanation, caveats).

IMPORTANT: These indicators surface patterns that *may* deserve further
investigation. They are not evidence of wrongdoing, corruption, or misconduct.
Always apply contextual judgement before drawing any conclusions.
"""

from __future__ import annotations

import polars as pl

from anac_ocds.config import THRESHOLD_WINDOW_PCT, THRESHOLDS

FlagResult = tuple[pl.DataFrame, str, str]


def repeated_supplier_awards(
    df: pl.DataFrame,
    buyer_col: str = "buyer_name",
    supplier_col: str = "supplier_name",
    value_col: str = "contract_value",
    min_awards: int = 5,
) -> FlagResult:
    """Identify buyer–supplier pairs with a high number of repeated awards.

    Args:
        df: Contracts DataFrame from releases_to_contracts().
        buyer_col: Column containing buyer names.
        supplier_col: Column containing supplier names.
        value_col: Column containing contract values.
        min_awards: Minimum number of awards to flag a pair.

    Returns:
        (results, explanation, caveats)
    """
    if df.is_empty() or supplier_col not in df.columns:
        return _empty(["buyer_name", "supplier_name", "award_count", "total_value"])

    results = (
        df.filter(pl.col(supplier_col).is_not_null() & pl.col(buyer_col).is_not_null())
        .group_by([buyer_col, supplier_col])
        .agg(
            pl.len().alias("award_count"),
            pl.col(value_col).drop_nulls().sum().alias("total_value"),
        )
        .filter(pl.col("award_count") >= min_awards)
        .sort("award_count", descending=True)
    )

    explanation = (
        f"These buyer–supplier pairs have {min_awards} or more awards recorded together. "
        "Frequent awards to the same supplier by the same buyer may be a pattern worth "
        "reviewing, particularly where direct-award procedures are used."
    )
    caveats = (
        "High award counts can reflect legitimate framework agreements, long-term "
        "specialised services, or data covering multiple years. This is not evidence "
        "of wrongdoing and requires contextual verification."
    )
    return results, explanation, caveats


def awards_below_threshold(
    df: pl.DataFrame,
    value_col: str = "contract_value",
    thresholds: dict[str, float] | None = None,
    window_pct: float = THRESHOLD_WINDOW_PCT,
) -> FlagResult:
    """Flag contracts whose value falls just below a procurement threshold.

    A value within `window_pct` below a threshold (e.g. 10%) may suggest
    deliberate splitting or structuring to avoid a higher-scrutiny procedure.

    Args:
        df: Contracts DataFrame.
        value_col: Column containing contract values (EUR).
        thresholds: Dict of label → threshold value. Defaults to config.THRESHOLDS.
        window_pct: Fraction below threshold to consider a flag (default 0.10 = 10%).
    """
    if df.is_empty() or value_col not in df.columns:
        return _empty(["ocid", "cig", "buyer_name", "supplier_name",
                        "contract_value", "threshold_name", "threshold_value", "gap_pct"])

    active_thresholds = thresholds or THRESHOLDS

    flagged_frames = []
    for name, threshold in active_thresholds.items():
        lower = threshold * (1 - window_pct)
        chunk = (
            df.filter(
                pl.col(value_col).is_not_null()
                & (pl.col(value_col) >= lower)
                & (pl.col(value_col) < threshold)
            )
            .with_columns(
                pl.lit(name).alias("threshold_name"),
                pl.lit(threshold).alias("threshold_value"),
                ((threshold - pl.col(value_col)) / threshold * 100).round(1).alias("gap_pct"),
            )
        )
        flagged_frames.append(chunk)

    if not flagged_frames:
        return _empty(["ocid", "cig", "buyer_name", "supplier_name",
                        "contract_value", "threshold_name", "threshold_value", "gap_pct"])

    results = (
        pl.concat(flagged_frames)
        .select(
            [c for c in ["ocid", "cig", "buyer_name", "supplier_name", "contract_value",
                          "threshold_name", "threshold_value", "gap_pct"]
             if c in df.columns or c in ["threshold_name", "threshold_value", "gap_pct"]]
        )
        .sort("gap_pct")
    )

    pct_label = int(window_pct * 100)
    explanation = (
        f"These contracts have values within {pct_label}% below a standard Italian "
        "procurement threshold. Values just under thresholds can indicate deliberate "
        "structuring to avoid mandatory competitive tendering — a pattern worth reviewing."
    )
    caveats = (
        "Many contracts legitimately fall below thresholds. The proximity to a threshold "
        "alone is not evidence of manipulation. Review the procedure type, whether the "
        "contract is part of a series, and whether other contracts with the same supplier "
        "were awarded around the same time. Not evidence of wrongdoing."
    )
    return results, explanation, caveats


def single_bidder_tenders(
    df: pl.DataFrame,
    method_col: str = "procurement_method",
    num_bidders_col: str = "num_tenderers",
) -> FlagResult:
    """Flag open or restricted procedures that received only one bid.

    Single-bidder competitive procedures may indicate a market with limited
    competition, over-specific requirements, or inadequate publication reach.

    Note: Direct awards (affidamento diretto) are excluded because a single
    supplier is expected by design in that procedure type.
    """
    if df.is_empty() or num_bidders_col not in df.columns:
        return _empty(["ocid", "cig", "buyer_name", "supplier_name",
                        "contract_value", "procurement_method", "num_tenderers"])

    # Exclude direct awards where a single bidder is the norm
    direct_award_values = {"direct", "limited", "directAward", "affidamentoDiretto"}

    results = (
        df.filter(
            pl.col(num_bidders_col).is_not_null()
            & (pl.col(num_bidders_col) == 1)
            & ~pl.col(method_col).is_in(list(direct_award_values))
        )
        .select(
            [c for c in ["ocid", "cig", "buyer_name", "supplier_name",
                          "contract_value", method_col, num_bidders_col]
             if c in df.columns]
        )
        .sort("contract_value", descending=True, nulls_last=True)
    )

    explanation = (
        "These contracts used a competitive procurement procedure (open or restricted) "
        "but received only one bid. A single response to a competitive procedure may "
        "indicate limited market interest, overly restrictive specifications, or "
        "inadequate publication — a pattern worth reviewing."
    )
    caveats = (
        "Single-bidder outcomes can be entirely legitimate in specialised or low-value "
        "markets. The 'numberOfTenderers' field may also be absent or incorrectly "
        "populated in ANAC data. Verify against original tender documentation. "
        "Not evidence of wrongdoing."
    )
    return results, explanation, caveats


# ------------------------------------------------------------------
# Internal helpers
# ------------------------------------------------------------------

def _empty(columns: list[str]) -> FlagResult:
    return pl.DataFrame({c: [] for c in columns}), "", ""
