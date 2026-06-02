# Data Dictionary

Fields produced by `releases_to_contracts()` from OCDS release JSON.

| Column | Type | Source | Description |
|---|---|---|---|
| `ocid` | str | `release.ocid` | OCDS global identifier for the contracting process |
| `release_id` | str | `release.id` | Unique ID for this specific release |
| `release_date` | str | `release.date` | ISO 8601 date/time of publication |
| `cig` | str | `release.tender.id` | CIG — Codice Identificativo Gara (Italian procurement ID) |
| `buyer_name` | str | parties[role=buyer].name | Name of the contracting authority |
| `buyer_id` | str | parties[role=buyer].identifier.id | Tax code (codice fiscale) of the buyer |
| `supplier_name` | str | awards[0].suppliers[0].name | Name of the awarded supplier |
| `supplier_id` | str | awards[0].suppliers[0].identifier.id | Tax code of the supplier |
| `tender_title` | str | `tender.title` | Title of the procurement procedure |
| `tender_description` | str | `tender.description` | Full description |
| `procurement_method` | str | `tender.procurementMethod` | OCDS method: `open`, `selective`, `limited`, `direct` |
| `procurement_method_details` | str | `tender.procurementMethodDetails` | Italian procedure name (e.g. `affidamento diretto`) |
| `num_tenderers` | int | `tender.numberOfTenderers` | Number of bids received |
| `award_date` | str | `awards[0].date` | Date the award was made |
| `contract_value` | float | `contracts[0].value.amount` | Contract value in euros |
| `currency` | str | `contracts[0].value.currency` | Currency code (almost always `EUR`) |
| `start_date` | str | `contracts[0].period.startDate` | Contract start date |
| `end_date` | str | `contracts[0].period.endDate` | Contract end date |
| `cpv_codes` | str | `tender.items[].classification.id` | Comma-separated CPV codes |

## Notes

- Date fields are ISO 8601 strings. Convert to `pl.Date` with `pl.col("award_date").str.to_date(format="%Y-%m-%d")` as needed.
- `contract_value` may be null if neither the contract nor the award record includes a value.
- When a release has multiple awards or contracts, one row is produced per contract. The `ocid` may therefore repeat.
- `num_tenderers` is often missing in ANAC data. Treat nulls as unknown, not zero.
