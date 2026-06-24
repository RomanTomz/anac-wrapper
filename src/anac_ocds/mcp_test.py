"""Small command-line playground for the ANAC MCP tool functions.

This entrypoint does not start an MCP transport. It exercises the same underlying
package functions and prints JSON so you can quickly inspect payload shapes.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from anac_ocds import red_flags
from anac_ocds.bulk import cache_status, search_awards
from anac_ocds.client import Client
from anac_ocds.normalise import releases_to_contracts


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _load_fixture() -> list[dict[str, Any]]:
    path = _repo_root() / "tests" / "fixtures" / "sample_release.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]


def _print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False, default=str))


def offline_demo() -> dict[str, Any]:
    """Run a no-network demo using the sample OCDS fixture."""
    releases = _load_fixture()
    contracts = releases_to_contracts(releases)
    repeated, repeated_explanation, repeated_caveats = red_flags.repeated_supplier_awards(
        contracts,
        min_awards=1,
    )
    thresholds, thresholds_explanation, thresholds_caveats = red_flags.awards_below_threshold(
        contracts,
    )
    single, single_explanation, single_caveats = red_flags.single_bidder_tenders(contracts)

    return {
        "mode": "offline-fixture",
        "release_count": len(releases),
        "contracts": {
            "count": contracts.height,
            "columns": contracts.columns,
            "rows": contracts.to_dicts(),
        },
        "red_flags": {
            "repeated_supplier_awards": {
                "count": repeated.height,
                "rows": repeated.to_dicts(),
                "explanation": repeated_explanation,
                "caveats": repeated_caveats,
            },
            "awards_below_threshold": {
                "count": thresholds.height,
                "rows": thresholds.to_dicts(),
                "explanation": thresholds_explanation,
                "caveats": thresholds_caveats,
            },
            "single_bidder_tenders": {
                "count": single.height,
                "rows": single.to_dicts(),
                "explanation": single_explanation,
                "caveats": single_caveats,
            },
        },
    }


def live_demo(args: argparse.Namespace) -> dict[str, Any]:
    """Run a live API demo and optionally normalise the returned releases."""
    with Client() as client:
        releases = client.search_contracts(
            buyer=args.buyer,
            supplier=args.supplier,
            cig=args.cig,
            ocid=args.ocid,
            year=args.year,
            limit=args.limit,
        )
    contracts = releases_to_contracts(releases)
    return {
        "mode": "live-api",
        "release_count": len(releases),
        "contract_count": contracts.height,
        "contracts": contracts.to_dicts(),
        "warning": (
            "CIG/OCID lookups are direct. Buyer/supplier/year searches are limited "
            "batch filters and may not cover the full database."
        ),
    }


def bulk_demo(args: argparse.Namespace) -> dict[str, Any]:
    """Run a bulk dataset demo."""
    df = search_awards(
        supplier=args.supplier,
        year=args.year,
        start_date=args.start_date,
        end_date=args.end_date,
        min_value=args.min_value,
        max_value=args.max_value,
        limit=args.limit,
        force_refresh=args.force_refresh,
    )
    return {
        "mode": "bulk-awards",
        "count": df.height,
        "columns": df.columns,
        "rows": df.to_dicts(),
        "cache_status": cache_status(),
        "warning": "Bulk data does not include buyer names; use CIGs for full OCDS lookups.",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Playground for ANAC OCDS MCP-style payloads.",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    sub.add_parser("offline", help="Run the no-network fixture demo (default).")

    live = sub.add_parser("live", help="Query the live OCDS API and normalise results.")
    live.add_argument("--buyer")
    live.add_argument("--supplier")
    live.add_argument("--cig")
    live.add_argument("--ocid")
    live.add_argument("--year", type=int)
    live.add_argument("--limit", type=int, default=10)

    bulk = sub.add_parser("bulk", help="Query ANAC bulk award datasets.")
    bulk.add_argument("--supplier")
    bulk.add_argument("--year", type=int)
    bulk.add_argument("--start-date")
    bulk.add_argument("--end-date")
    bulk.add_argument("--min-value", type=float)
    bulk.add_argument("--max-value", type=float)
    bulk.add_argument("--limit", type=int, default=10)
    bulk.add_argument("--force-refresh", action="store_true")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    command = args.command or "offline"
    if command == "offline":
        _print(offline_demo())
    elif command == "live":
        _print(live_demo(args))
    elif command == "bulk":
        _print(bulk_demo(args))


if __name__ == "__main__":
    main()
