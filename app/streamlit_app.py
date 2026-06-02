"""ANAC OCDS Investigator — Streamlit app.

Run with:
    uv run streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import polars as pl
import streamlit as st

from anac_ocds import AnacClientError, AnacTimeoutError, Client, red_flags, releases_to_contracts
from anac_ocds import bulk as bulk_module
from anac_ocds.bulk import BulkDownloadError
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


def _get_bulk_df() -> pl.DataFrame | None:
    return st.session_state.get("bulk_df")


def _set_bulk_df(df: pl.DataFrame) -> None:
    st.session_state["bulk_df"] = df


# ------------------------------------------------------------------
# Sidebar / navigation
# ------------------------------------------------------------------

st.sidebar.title("ANAC OCDS Investigator")
st.sidebar.caption("Italian public procurement data explorer")
page = st.sidebar.radio(
    "Navigate",
    ["Search", "Bulk Search", "Profile", "Red Flags", "Export"],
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

    tab_direct, tab_daterange = st.tabs(["Direct lookup", "Date-range search"])

    # ── Tab 1: Direct lookup ──────────────────────────────────────
    with tab_direct:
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
                year = st.number_input(
                    "Year", min_value=2010, max_value=2030, value=None, step=1
                )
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
                            "Switch to **Profile**, **Red Flags**, or **Export** to explore."
                        )

        df = _get_df()
        if df is not None and not df.is_empty() and not submitted:
            st.info(
                f"Current dataset: **{len(df):,}** contracts loaded. "
                "Use the form above to run a new search."
            )

    # ── Tab 2: Date-range search ──────────────────────────────────
    with tab_daterange:
        st.caption(
            "Fetches a pool of OCIDs from the API and retrieves each release concurrently. "
            "Includes full buyer and supplier names. "
            "Results are filtered to the selected date window."
        )
        with st.form("daterange_form"):
            col1, col2 = st.columns(2)
            with col1:
                start_date = st.date_input("Start date", value=None)
                dr_buyer = st.text_input(
                    "Buyer (optional)", placeholder="e.g. Comune di Roma", key="dr_buyer"
                )
            with col2:
                end_date = st.date_input("End date", value=None)
                dr_supplier = st.text_input(
                    "Supplier (optional)", placeholder="e.g. Forniture SpA", key="dr_supplier"
                )
            dr_limit = st.slider(
                "Max records", min_value=10, max_value=500, value=100, step=10, key="dr_limit"
            )
            dr_submitted = st.form_submit_button("Search by date range", type="primary")

        if dr_submitted:
            if not start_date or not end_date:
                st.warning("Please select both a start date and an end date.")
            elif end_date < start_date:
                st.warning("End date must be on or after start date.")
            else:
                with st.spinner("Fetching releases concurrently…"):
                    try:
                        client = Client()
                        releases = client.search_by_date_range(
                            start_date=str(start_date),
                            end_date=str(end_date),
                            buyer=dr_buyer or None,
                            supplier=dr_supplier or None,
                            limit=dr_limit,
                        )
                        df = releases_to_contracts(releases)
                        _set_df(df)
                    except AnacTimeoutError:
                        st.error("Request timed out. Try a narrower date range.")
                        df = None
                    except AnacClientError as exc:
                        st.error(f"API error: {exc}")
                        df = None

                if df is not None:
                    if df.is_empty():
                        st.info("No releases found in this date range.")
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


# ------------------------------------------------------------------
# Page: Bulk Search
# ------------------------------------------------------------------

elif page == "Bulk Search":
    st.title("Bulk Supplier Search")
    st.markdown(
        "Search across all ANAC procurement records using locally cached monthly exports. "
        "Much faster than the API for large-scale supplier lookups, "
        "but **buyer names are not available** in the bulk data."
    )
    st.caption(
        "Files are downloaded from the ANAC open data portal (~150–200 MB each) "
        "and cached locally. Re-downloaded automatically after 7 days."
    )

    # Show cache status
    status = bulk_module.cache_status()
    with st.expander("Cache status", expanded=False):
        for name, info in status.items():
            st.write(f"**{name}**: {info}")

    with st.form("bulk_form"):
        col1, col2 = st.columns(2)
        with col1:
            b_supplier = st.text_input(
                "Supplier name (required)", placeholder="e.g. Costruzioni SpA"
            )
            b_year = st.number_input(
                "Year (optional)", min_value=2000, max_value=2030, value=None, step=1,
                key="b_year",
            )
        with col2:
            b_min = st.number_input(
                "Min award value (EUR)", min_value=0.0, value=None, step=1000.0, key="b_min"
            )
            b_max = st.number_input(
                "Max award value (EUR)", min_value=0.0, value=None, step=1000.0, key="b_max"
            )
        b_limit = st.slider(
            "Max records", min_value=10, max_value=2000, value=200, step=10, key="b_limit"
        )
        force = st.checkbox("Force re-download", value=False)
        b_submitted = st.form_submit_button("Search bulk data", type="primary")

    if b_submitted:
        if not b_supplier:
            st.warning("Please enter a supplier name to search.")
        else:
            progress_bar = st.progress(0.0, text="Downloading datasets…")

            def _progress(frac: float) -> None:
                progress_bar.progress(min(frac, 1.0), text=f"Downloading… {frac*100:.0f}%")

            try:
                with st.spinner("Searching bulk data…"):
                    df_bulk = bulk_module.search_awards(
                        supplier=b_supplier or None,
                        year=int(b_year) if b_year else None,
                        min_value=float(b_min) if b_min is not None else None,
                        max_value=float(b_max) if b_max is not None else None,
                        limit=b_limit,
                        force_refresh=force,
                        progress_callback=_progress,
                    )
                    _set_bulk_df(df_bulk)
                progress_bar.empty()
            except BulkDownloadError as exc:
                progress_bar.empty()
                st.error(f"Download failed: {exc}")
                df_bulk = None

            if df_bulk is not None:
                if df_bulk.is_empty():
                    st.info("No records matched.")
                else:
                    st.success(f"Found **{len(df_bulk):,}** record(s).")
                    st.dataframe(df_bulk, use_container_width=True, hide_index=True)
                    st.caption(
                        "Buyer names are not available in bulk data. "
                        "Use a CIG from the table above in the **Search** page for full details."
                    )
                    st.download_button(
                        label="Download CSV",
                        data=df_bulk.write_csv().encode(),
                        file_name="anac_bulk_awards.csv",
                        mime="text/csv",
                    )

    df_bulk = _get_bulk_df()
    if df_bulk is not None and not df_bulk.is_empty() and not b_submitted:
        st.info(
            f"Last bulk search: **{len(df_bulk):,}** records loaded. "
            "Run a new search above."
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
    bulk_df = _get_bulk_df()

    if (df is None or df.is_empty()) and (bulk_df is None or bulk_df.is_empty()):
        st.info("Run a search first to load data.")
        st.stop()

    if df is not None and not df.is_empty():
        st.subheader("OCDS search results")
        st.markdown(f"**{len(df):,}** contracts from API search.")
        st.dataframe(df.head(5), use_container_width=True, hide_index=True)
        st.caption("Preview shows first 5 rows.")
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

    if bulk_df is not None and not bulk_df.is_empty():
        st.markdown("---")
        st.subheader("Bulk search results")
        st.markdown(f"**{len(bulk_df):,}** records from bulk data search.")
        st.dataframe(bulk_df.head(5), use_container_width=True, hide_index=True)
        st.caption("Preview shows first 5 rows.")
        st.download_button(
            label="Download bulk CSV",
            data=bulk_df.write_csv().encode(),
            file_name="anac_bulk_awards.csv",
            mime="text/csv",
        )

    st.markdown(
        "Parquet is recommended for large datasets and works natively with polars, "
        "pandas, DuckDB, and most BI tools."
    )
