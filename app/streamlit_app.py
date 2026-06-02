"""ANAC OCDS Investigator — Streamlit app.

Run with:
    uv run streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import polars as pl
import streamlit as st

from anac_ocds import AnacClientError, AnacTimeoutError, Client, red_flags, releases_to_contracts
from anac_ocds.exports import to_bytes_csv, to_bytes_parquet

st.set_page_config(
    page_title="ANAC OCDS Investigator",
    page_icon="🔍",
    layout="wide",
)

DISCLAIMER = (
    "**Disclaimer:** This tool surfaces procurement patterns that *may* deserve further "
    "investigation. It does not detect corruption, prove misconduct, or replace legal, "
    "journalistic, or audit judgement."
)


# ------------------------------------------------------------------
# Session state helpers
# ------------------------------------------------------------------

def _get_df() -> pl.DataFrame | None:
    return st.session_state.get("contracts_df")


def _set_df(df: pl.DataFrame) -> None:
    st.session_state["contracts_df"] = df


# ------------------------------------------------------------------
# Sidebar / navigation
# ------------------------------------------------------------------

st.sidebar.title("ANAC OCDS Investigator")
st.sidebar.caption("Italian public procurement data explorer")
page = st.sidebar.radio(
    "Navigate",
    ["Search", "Profile", "Red Flags", "Export"],
    label_visibility="collapsed",
)
st.sidebar.markdown("---")
st.sidebar.info(DISCLAIMER)


# ------------------------------------------------------------------
# Page: Search
# ------------------------------------------------------------------

if page == "Search":
    st.title("Search Contracts")
    st.markdown(
        "Search ANAC's public procurement database. Results are normalised from raw OCDS data."
    )
    st.caption(
        "**CIG search** queries the API directly. "
        "**Buyer / supplier / year** filters work on a local batch of recent releases — "
        "they do not search the full ANAC database."
    )

    with st.form("search_form"):
        col1, col2 = st.columns(2)
        with col1:
            buyer = st.text_input(
                "Contracting authority (buyer)", placeholder="e.g. Comune di Roma"
            )
            cig = st.text_input("CIG code", placeholder="e.g. ABC1234567")
        with col2:
            supplier = st.text_input("Supplier name", placeholder="e.g. Forniture SpA")
            year = st.number_input("Year", min_value=2010, max_value=2030, value=None, step=1)
        limit = st.slider("Max records", min_value=10, max_value=500, value=100, step=10)
        submitted = st.form_submit_button("Search", type="primary")

    if submitted:
        if not any([buyer, supplier, cig]):
            st.warning("Please enter at least one search term.")
        else:
            with st.spinner("Fetching from ANAC API…"):
                try:
                    client = Client()
                    releases = client.search_contracts(
                        buyer=buyer or None,
                        supplier=supplier or None,
                        cig=cig or None,
                        year=int(year) if year else None,
                        limit=limit,
                    )
                    df = releases_to_contracts(releases)
                    _set_df(df)
                except AnacTimeoutError:
                    st.error("Request timed out. The ANAC API may be slow — try again.")
                    df = None
                except AnacClientError as exc:
                    st.error(f"API error: {exc}")
                    df = None

            if df is not None:
                if df.is_empty():
                    st.info("No results found for this query.")
                else:
                    st.success(f"Found **{len(df):,}** contract(s).")
                    st.dataframe(
                        df.select([
                            "cig", "buyer_name", "supplier_name",
                            "tender_title", "procurement_method",
                            "contract_value", "currency", "award_date",
                        ]),
                        use_container_width=True,
                        hide_index=True,
                    )
                    st.caption(
                        "Switch to **Profile**, **Red Flags**, or **Export** to explore further."
                    )

    df = _get_df()
    if df is not None and not df.is_empty() and not submitted:
        st.info(
            f"Current dataset: **{len(df):,}** contracts loaded. "
            "Use the form above to run a new search."
        )


# ------------------------------------------------------------------
# Page: Profile
# ------------------------------------------------------------------

elif page == "Profile":
    st.title("Supplier / Buyer Profile")

    df = _get_df()
    if df is None or df.is_empty():
        st.info("Run a search first to load data.")
        st.stop()

    profile_type = st.radio("Profile type", ["Supplier", "Buyer"], horizontal=True)
    name_col = "supplier_name" if profile_type == "Supplier" else "buyer_name"

    names = sorted(df[name_col].drop_nulls().unique().to_list())
    if not names:
        st.warning(f"No {profile_type.lower()} names found in the current dataset.")
        st.stop()

    selected = st.selectbox(f"Select {profile_type.lower()}", names)

    filtered = df.filter(pl.col(name_col) == selected)

    # --- Summary stats ---
    total_value = filtered["contract_value"].drop_nulls().sum()
    n_contracts = len(filtered)
    if profile_type == "Supplier":
        n_counterparties = filtered["buyer_name"].drop_nulls().n_unique()
        counterparty_label = "Unique buyers"
    else:
        n_counterparties = filtered["supplier_name"].drop_nulls().n_unique()
        counterparty_label = "Unique suppliers"

    award_dates = filtered["award_date"].drop_nulls()
    date_range = (
        f"{award_dates.min()} → {award_dates.max()}" if not award_dates.is_empty() else "—"
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total contracts", f"{n_contracts:,}")
    c2.metric("Total value (EUR)", f"€{total_value:,.0f}" if total_value else "—")
    c3.metric(counterparty_label, f"{n_counterparties:,}")
    c4.metric("Award date range", date_range)

    st.markdown("---")
    st.subheader("Contracts")
    st.dataframe(
        filtered.select([
            c for c in [
                "cig", "buyer_name" if profile_type == "Supplier" else "supplier_name",
                "tender_title", "procurement_method", "contract_value",
                "currency", "award_date", "start_date", "end_date",
            ] if c in filtered.columns
        ]),
        use_container_width=True,
        hide_index=True,
    )


# ------------------------------------------------------------------
# Page: Red Flags
# ------------------------------------------------------------------

elif page == "Red Flags":
    st.title("Red Flag Indicators")
    st.warning(DISCLAIMER)

    df = _get_df()
    if df is None or df.is_empty():
        st.info("Run a search first to load data.")
        st.stop()

    st.markdown(
        f"Analysing **{len(df):,}** contracts for patterns worth reviewing."
    )

    # ── Repeated awards ──────────────────────────────────────────
    st.markdown("---")
    st.subheader("1. Repeated Awards to Same Supplier")
    min_awards = st.slider("Minimum award count", 2, 20, 5, key="min_awards")
    result1, expl1, caveats1 = red_flags.repeated_supplier_awards(df, min_awards=min_awards)
    if not result1.is_empty():
        st.info(expl1)
        st.dataframe(result1, use_container_width=True, hide_index=True)
        st.caption(f"⚠️ {caveats1}")
    else:
        st.success(f"No buyer–supplier pairs with {min_awards}+ awards found.")

    # ── Values below threshold ───────────────────────────────────
    st.markdown("---")
    st.subheader("2. Values Just Below Procurement Thresholds")
    window = st.slider("Window below threshold (%)", 1, 20, 10, key="window_pct") / 100
    result2, expl2, caveats2 = red_flags.awards_below_threshold(df, window_pct=window)
    if not result2.is_empty():
        st.info(expl2)
        st.dataframe(result2, use_container_width=True, hide_index=True)
        st.caption(f"⚠️ {caveats2}")
    else:
        st.success("No contracts found within the threshold window.")

    # ── Single-bidder tenders ────────────────────────────────────
    st.markdown("---")
    st.subheader("3. Single-Bidder Competitive Procedures")
    result3, expl3, caveats3 = red_flags.single_bidder_tenders(df)
    if not result3.is_empty():
        st.info(expl3)
        st.dataframe(result3, use_container_width=True, hide_index=True)
        st.caption(f"⚠️ {caveats3}")
    else:
        st.success("No single-bidder competitive procedures found.")


# ------------------------------------------------------------------
# Page: Export
# ------------------------------------------------------------------

elif page == "Export":
    st.title("Export Data")

    df = _get_df()
    if df is None or df.is_empty():
        st.info("Run a search first to load data.")
        st.stop()

    st.markdown(f"Current dataset: **{len(df):,}** contracts.")
    st.dataframe(df.head(5), use_container_width=True, hide_index=True)
    st.caption("Preview shows first 5 rows.")

    st.markdown("---")
    col1, col2 = st.columns(2)

    with col1:
        st.download_button(
            label="Download CSV",
            data=to_bytes_csv(df),
            file_name="anac_contracts.csv",
            mime="text/csv",
        )

    with col2:
        st.download_button(
            label="Download Parquet",
            data=to_bytes_parquet(df),
            file_name="anac_contracts.parquet",
            mime="application/octet-stream",
        )

    st.markdown(
        "Parquet is recommended for large datasets and works natively with polars, "
        "pandas, DuckDB, and most BI tools."
    )
