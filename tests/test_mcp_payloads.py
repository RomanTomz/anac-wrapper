"""Tests for MCP-style offline playground payloads."""

from __future__ import annotations

from anac_ocds.mcp_test import offline_demo


def test_offline_demo_returns_contracts_and_red_flags() -> None:
    payload = offline_demo()

    assert payload["mode"] == "offline-fixture"
    assert payload["release_count"] >= 1
    assert payload["contracts"]["count"] >= 1
    assert "red_flags" in payload


def test_offline_demo_red_flag_payloads_are_json_shapes() -> None:
    payload = offline_demo()
    red_flags = payload["red_flags"]

    assert red_flags["repeated_supplier_awards"]["count"] >= 0
    assert red_flags["awards_below_threshold"]["count"] >= 0
    assert red_flags["single_bidder_tenders"]["count"] >= 0
    assert "explanation" in red_flags["repeated_supplier_awards"]
    assert "caveats" in red_flags["single_bidder_tenders"]
