"""Flatten OCDS release JSON into analyst-friendly polars DataFrames."""

from __future__ import annotations

import polars as pl

from anac_ocds.utils import find_party, safe_get


def releases_to_contracts(releases: list[dict]) -> pl.DataFrame:
    """Convert a list of raw OCDS release dicts into a contracts DataFrame.

    One row per contract (or per award if no contracts present). Fields
    are extracted from the standard OCDS structure.
    """
    rows = []
    for release in releases:
        rows.extend(_extract_rows(release))

    if not rows:
        return _empty_contracts_df()

    return pl.from_dicts(rows, infer_schema_length=len(rows))


def _extract_rows(release: dict) -> list[dict]:
    """Extract one row per contract from a single OCDS release."""
    parties = release.get("parties") or []
    tender = release.get("tender") or {}
    awards = release.get("awards") or []
    contracts = release.get("contracts") or []

    # ANAC API populates release.buyer directly with {name, id}
    release_buyer = release.get("buyer") or {}
    party_buyer = find_party(parties, "buyer") or {}
    buyer_name = (
        release_buyer.get("name")
        or party_buyer.get("name")
        or safe_get(party_buyer, "identifier", "legalName")
    )
    # Prefer the bare codice fiscale from party identifier over the compound party reference ID
    buyer_id = (
        safe_get(party_buyer, "identifier", "id")
        or release_buyer.get("id")
        or party_buyer.get("id")
    )

    # CIG is stored in tender.id in ANAC OCDS data
    cig = tender.get("id")
    cpv_codes = _extract_cpv(tender)

    # Build an award lookup by award ID
    award_lookup: dict[str, dict] = {a.get("id", ""): a for a in awards}

    rows = []

    if contracts:
        for contract in contracts:
            award = award_lookup.get(contract.get("awardID") or "", {})
            rows.append(
                _build_row(release, tender, contract, award, buyer_name, buyer_id, cig, cpv_codes)
            )
    elif awards:
        # No contracts in this release — use awards as the base row
        for award in awards:
            rows.append(
                _build_row(release, tender, {}, award, buyer_name, buyer_id, cig, cpv_codes)
            )
    else:
        # Tender-only release
        rows.append(
            _build_row(release, tender, {}, {}, buyer_name, buyer_id, cig, cpv_codes)
        )

    return rows


def _build_row(
    release: dict,
    tender: dict,
    contract: dict,
    award: dict,
    buyer_name: str | None,
    buyer_id: str | None,
    cig: str | None,
    cpv_codes: str,
) -> dict:
    suppliers = award.get("suppliers") or []
    supplier = suppliers[0] if suppliers else {}
    supplier_name = supplier.get("name")
    supplier_id = safe_get(supplier, "identifier", "id") or supplier.get("id")

    # ANAC API: contracts have no value field; use award value (amount is a string in the spec)
    value_obj = award.get("value") or tender.get("value") or {}
    contract_value = value_obj.get("amount")

    period = contract.get("period") or {}

    return {
        "ocid": release.get("ocid"),
        "release_id": release.get("id"),
        "release_date": release.get("date"),
        "cig": cig,
        "buyer_name": buyer_name,
        "buyer_id": buyer_id,
        "supplier_name": supplier_name,
        "supplier_id": supplier_id,
        "tender_title": tender.get("title"),
        "tender_description": tender.get("description"),
        "procurement_method": tender.get("procurementMethod"),
        "procurement_method_details": tender.get("procurementMethodDetails"),
        "num_tenderers": tender.get("numberOfTenderers"),
        "award_date": safe_get(award, "date") if award else None,
        "contract_value": _to_float(contract_value),
        "currency": value_obj.get("currency", "EUR"),
        "start_date": period.get("startDate"),
        "end_date": period.get("endDate"),
        "cpv_codes": cpv_codes,
    }


def _to_float(value) -> float | None:
    """Parse a value to float; handles both numeric and string amounts."""
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _extract_cpv(tender: dict) -> str:
    items = tender.get("items") or []
    codes = [
        safe_get(item, "classification", "id")
        for item in items
        if safe_get(item, "classification", "id")
    ]
    return ", ".join(str(c) for c in codes)


def _empty_contracts_df() -> pl.DataFrame:
    schema = {
        "ocid": pl.Utf8,
        "release_id": pl.Utf8,
        "release_date": pl.Utf8,
        "cig": pl.Utf8,
        "buyer_name": pl.Utf8,
        "buyer_id": pl.Utf8,
        "supplier_name": pl.Utf8,
        "supplier_id": pl.Utf8,
        "tender_title": pl.Utf8,
        "tender_description": pl.Utf8,
        "procurement_method": pl.Utf8,
        "procurement_method_details": pl.Utf8,
        "num_tenderers": pl.Int64,
        "award_date": pl.Utf8,
        "contract_value": pl.Float64,
        "currency": pl.Utf8,
        "start_date": pl.Utf8,
        "end_date": pl.Utf8,
        "cpv_codes": pl.Utf8,
    }
    return pl.DataFrame(schema=schema)
