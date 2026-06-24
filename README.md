# ANAC OCDS Investigator

A Python toolkit and lightweight Streamlit app for exploring Italian public procurement data from ANAC's public OCDS API.

> **Disclaimer:** This project helps identify procurement patterns that may deserve further investigation. It does not detect corruption, prove misconduct, or replace legal, journalistic, or audit judgement.

---

## What it does

- Searches ANAC's public procurement database by buyer, supplier, CIG code, or year
- Normalises nested OCDS JSON into clean polars DataFrames
- Flags patterns worth reviewing: repeated awards, values just below thresholds, single-bidder procedures
- Exports results to CSV or Parquet
- Provides a 4-page Streamlit app for interactive exploration without writing code

## Who it is for

- Investigative journalists
- Data journalists and analysts comfortable with Python
- Anti-corruption researchers and civic-tech groups
- Public-sector analysts and local authorities

## What ANAC OCDS data is

ANAC (Autorità Nazionale Anticorruzione) publishes Italian public contract data following the [Open Contracting Data Standard (OCDS)](https://standard.open-contracting.org/). The API is public and requires no authentication. Each record — called a *release* — covers a contracting process from planning through tender, award, and contract.

The API is at: `https://dati.anticorruzione.it/opendata/ocds/api/`

---

## Install

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone <repo-url>
cd anac-wrapper
uv sync
```

---

## Quickstart

```python
from anac_ocds import Client, releases_to_contracts

client = Client()

# Search by buyer name
releases = client.search_contracts(buyer="Comune di Roma", year=2023, limit=100)

# Normalise to a polars DataFrame
df = releases_to_contracts(releases)
print(df.head())
```

### Run red flag indicators

```python
from anac_ocds import red_flags

# Repeated awards to the same supplier
result, explanation, caveats = red_flags.repeated_supplier_awards(df, min_awards=5)
print(explanation)
print(result)

# Values just below procurement thresholds
result2, explanation2, _ = red_flags.awards_below_threshold(df)

# Single-bidder competitive procedures
result3, explanation3, _ = red_flags.single_bidder_tenders(df)
```

### Export results

```python
from anac_ocds.exports import to_csv, to_parquet

to_csv(df, "contracts.csv")
to_parquet(df, "contracts.parquet")
```

---

## Streamlit app

```bash
PYTHONPATH=src uv run streamlit run app/streamlit_app.py
```

The app has four pages:

| Page | What it does |
|---|---|
| **Search** | Search by buyer, supplier, CIG, or year |
| **Profile** | Summary stats and contracts table for any supplier or buyer |
| **Red Flags** | All three indicators with adjustable thresholds |
| **Export** | Download current results as CSV or Parquet |

---

## Notebooks

```bash
PYTHONPATH=src uv run jupyter notebook notebooks/
```

- `01_api_exploration.ipynb` — end-to-end walkthrough: search → normalise → red flags → export

---

## Running tests

```bash
PYTHONPATH=src uv run pytest -v
```

## Linting

```bash
PYTHONPATH=src uv run ruff check .
```

---

## Project structure

```text
anac-wrapper/
├── src/
│   └── anac_ocds/
│       ├── __init__.py       # public surface: Client, releases_to_contracts
│       ├── client.py         # httpx API wrapper with pagination
│       ├── config.py         # base URL, thresholds, constants
│       ├── models.py         # pydantic OCDS release models
│       ├── normalise.py      # OCDS JSON → polars DataFrame
│       ├── red_flags.py      # investigation indicator functions
│       ├── exports.py        # CSV, Parquet, Excel output
│       └── utils.py          # shared helpers
├── app/
│   └── streamlit_app.py
├── notebooks/
│   └── 01_api_exploration.ipynb
├── tests/
│   ├── fixtures/             # sample OCDS JSON
│   ├── test_normalise.py
│   └── test_red_flags.py
└── docs/
    └── data_dictionary.md    # field reference for the contracts DataFrame
```

---

## API client note

The client's query parameter names (`denominazioneSa`, `denominazioneOe`, `dataPubblicazioneDa`) are based on common ANAC Spring Boot conventions. If the API uses different names, update `_build_params()` in `src/anac_ocds/client.py`. Check the Swagger UI at:

```
https://dati.anticorruzione.it/opendata/ocds/api/ui#/
```

---

## Italian procurement thresholds (2024)

Used by `red_flags.awards_below_threshold()`. Source: d.lgs. 36/2023.

| Threshold | Value |
|---|---|
| Direct award — goods/services | €140,000 |
| Direct award — works | €150,000 |
| EU threshold — goods/services (sub-central) | €221,000 |
| EU threshold — works | €5,538,000 |

---

## Limitations

- Data completeness depends on ANAC's publication practices. Many fields (`num_tenderers`, `end_date`) are frequently null.
- Supplier and buyer names are not deduplicated. Entity resolution (e.g. for name variants) is not implemented.
- Red flag indicators are statistical signals, not findings. Always verify against source documents.
- The API may return partial or delayed data for recent periods.

---

## Roadmap

- [ ] Verify and finalise API query parameter names against the live Swagger spec
- [ ] `missing_data_report()` — data quality audit function
- [ ] Buyer profile page (mirrors supplier profile)
- [ ] CIG hyperlink drill-through to ANAC portal
- [ ] `networks.py` — buyer–supplier edge list and concentration analysis
- [ ] DuckDB local analytics mode
- [ ] Cross-reference with company registry (Registro Imprese)
- [ ] Entity resolution for supplier name variants
- [ ] CLI tool
- [ ] Italian-language documentation

---

## Contributing

This is an open-source project. Contributions are welcome. Please:

1. Open an issue before large changes
2. Keep the ethical framing — indicators are leads, not conclusions
3. Add tests for any new normalisation or red flag logic
4. Run `ruff check .` before opening a PR

---

## MCP server

This package can also run as a Model Context Protocol (MCP) server so AI tools can query ANAC OCDS data through structured tools instead of hand-written Python.

### Start the server

```bash
uv run --extra mcp anac-ocds-mcp
```

The server exposes these tools:

| Tool | What it does |
|---|---|
| `get_release` | Fetch all OCDS releases for an OCID |
| `search_contracts` | Search live ANAC releases by CIG, OCID, buyer, supplier, or year |
| `normalise_releases` | Flatten raw OCDS releases into contract rows |
| `search_bulk_awards` | Search bulk award data by supplier, date, and value |
| `run_red_flags` | Run repeated-award, below-threshold, and single-bidder indicators |

It also exposes resources:

| Resource | What it provides |
|---|---|
| `anac://limitations` | Methodology, coverage, and red-flag caveats |
| `anac://thresholds` | Procurement thresholds used by the below-threshold indicator |
| `anac://cache-status` | Local bulk dataset cache status |

### Example MCP client usage

A typical MCP-enabled assistant can call tools like this:

```json
{
  "tool": "search_contracts",
  "arguments": {
    "cig": "1234567890",
    "limit": 10
  }
}
```

Then normalise and inspect the result:

```json
{
  "tool": "normalise_releases",
  "arguments": {
    "releases": "<releases returned by search_contracts>",
    "row_limit": 100
  }
}
```

And run investigative indicators:

```json
{
  "tool": "run_red_flags",
  "arguments": {
    "contracts": "<rows returned by normalise_releases>",
    "min_awards": 5,
    "threshold_window_pct": 0.1
  }
}
```

> Important: red-flag tools return investigative leads, not findings. Always verify against source documents.

### Test/playground entrypoint

Use the playground entrypoint to inspect MCP-style payloads without configuring an MCP client.

No-network fixture demo:

```bash
uv run anac-ocds-mcp-test
# same as: uv run anac-ocds-mcp-test offline
```

Live API demo:

```bash
uv run anac-ocds-mcp-test live --cig <CIG> --limit 5
```

Bulk supplier search demo:

```bash
uv run anac-ocds-mcp-test bulk --supplier "ACME" --year 2023 --limit 10
```

The live API and bulk demos may be slow because they call ANAC services. Buyer/supplier/year searches against the live OCDS API are batch filters, not guaranteed full-database searches; use `bulk` for broader supplier/date/value discovery and CIG lookups for full OCDS detail.
