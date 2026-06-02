"""HTTP client for the ANAC OCDS API.

Real API base: https://api.anticorruzione.it/opendata/ocds/api/v1/1.0.0
Swagger spec:  https://dati.anticorruzione.it/opendata/ocds/api/spec/swagger.json

Key API design constraints:
- GET /releases accepts only `limit` — no buyer/supplier text-search params.
- GET /releases/tender/{id} fetches all releases for a CIG (tender ID). Fast, direct.
- GET /releases/{ocid} fetches releases for an OCID. Fast, direct.
- Buyer/supplier name search requires fetching a batch and filtering in Python.
- The WAF blocks non-browser User-Agent strings; DEFAULT_HEADERS handles this.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

import httpx

from anac_ocds.config import (
    BASE_URL,
    DEFAULT_HEADERS,
    DEFAULT_PAGE_SIZE,
    DEFAULT_TIMEOUT,
    OCID_FETCH_WORKERS,
    SEARCH_BATCH_SIZE,
)


class AnacClientError(Exception):
    """Raised for API errors (4xx/5xx or unexpected response format)."""


class AnacTimeoutError(Exception):
    """Raised when a request to the ANAC API times out."""


class Client:
    """Synchronous client for the ANAC OCDS API."""

    def __init__(self, base_url: str | None = None, timeout: int = DEFAULT_TIMEOUT) -> None:
        self.base_url = (base_url or BASE_URL).rstrip("/")
        self._http = httpx.Client(timeout=timeout, headers=DEFAULT_HEADERS)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *_) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Low-level request
    # ------------------------------------------------------------------

    def _get(self, path: str, params: dict | None = None) -> list | dict:
        url = f"{self.base_url}{path}"
        try:
            response = self._http.get(url, params=params)
        except httpx.TimeoutException as exc:
            raise AnacTimeoutError(f"Request timed out: {url}") from exc

        if response.status_code >= 400:
            raise AnacClientError(
                f"API error {response.status_code} for {url}: {response.text[:200]}"
            )

        content_type = response.headers.get("content-type", "")
        if response.content and "json" not in content_type:
            raise AnacClientError(
                f"Unexpected content-type '{content_type}' from {url}. "
                "The WAF may be blocking this request — check the User-Agent header."
            )

        if not response.content:
            return []

        return response.json()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_release(self, ocid: str) -> list[dict]:
        """Fetch all releases for a given OCID."""
        raw = self._get(f"/releases/{ocid}")
        return _as_list(raw)

    def _get_ocids(self, limit: int) -> list[str]:
        """Fetch up to `limit` OCID strings from the API.

        /releases/ocids returns a list of {"value": "<ocid>"} objects.
        """
        raw = self._get("/releases/ocids", params={"limit": limit})
        items = raw if isinstance(raw, list) else (raw.get("content") or raw.get("releases") or [])
        result = []
        for o in items:
            if isinstance(o, dict):
                result.append(o.get("value") or o.get("ocid") or str(o))
            else:
                result.append(str(o))
        return result

    def search_by_date_range(
        self,
        start_date: str,
        end_date: str,
        buyer: str | None = None,
        supplier: str | None = None,
        limit: int = 200,
        max_workers: int = OCID_FETCH_WORKERS,
    ) -> list[dict]:
        """Fetch releases whose date falls within [start_date, end_date].

        Retrieves a pool of OCIDs from the API, fetches each concurrently, then
        filters by date range and optional buyer/supplier substring.

        Args:
            start_date: Inclusive lower bound, ISO format (e.g. "2024-01-01").
            end_date: Inclusive upper bound, ISO format (e.g. "2024-12-31").
            buyer: Buyer name substring (case-insensitive, in-memory filter).
            supplier: Supplier name substring (case-insensitive, in-memory filter).
            limit: Maximum records to return after filtering.
            max_workers: Number of concurrent OCID fetch threads.
        """
        # Fetch more OCIDs than limit to compensate for date-range filtering loss
        fetch_count = min(limit * 5, 500)
        ocids = self._get_ocids(fetch_count)

        releases: list[dict] = []
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {pool.submit(self.get_release, ocid): ocid for ocid in ocids}
            for future in as_completed(futures):
                try:
                    releases.extend(future.result())
                except (AnacClientError, AnacTimeoutError):
                    pass

        releases = [
            r for r in releases
            if _in_date_range(r.get("date") or "", start_date, end_date)
        ]

        if buyer or supplier:
            releases = _filter_releases(releases, buyer=buyer, supplier=supplier, year=None)

        return releases[:limit]

    def search_contracts(
        self,
        buyer: str | None = None,
        supplier: str | None = None,
        cig: str | None = None,
        ocid: str | None = None,
        year: int | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
    ) -> list[dict]:
        """Search ANAC releases and return matching records.

        Direct lookups (CIG, OCID) query the API exactly.
        Buyer/supplier/year searches fetch a batch of releases and filter in Python —
        they do not search the full ANAC database.

        Args:
            buyer: Buyer name substring (case-insensitive, in-memory filter).
            supplier: Supplier name substring (case-insensitive, in-memory filter).
            cig: CIG code — maps to tender ID for a direct API lookup.
            ocid: OCID identifier for a direct API lookup.
            year: Filter by release year (in-memory).
            limit: Maximum records to return.
        """
        # Direct lookups — fast, exact
        if cig:
            releases = _as_list(self._get(f"/releases/tender/{cig}"))
            return releases[:limit]

        if ocid:
            releases = _as_list(self._get(f"/releases/{ocid}"))
            return releases[:limit]

        # Batch fetch + in-memory filter
        batch_size = max(limit, SEARCH_BATCH_SIZE) if (buyer or supplier or year) else limit
        raw = self._get("/releases", params={"limit": batch_size})
        releases = _as_list(raw)

        if buyer or supplier or year:
            releases = _filter_releases(releases, buyer=buyer, supplier=supplier, year=year)

        return releases[:limit]


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------

def _as_list(raw: list | dict) -> list[dict]:
    """Normalise an API response to a plain list of release dicts."""
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        if "releases" in raw:
            return raw["releases"]
        if "content" in raw:
            return raw["content"]
    return []


def _in_date_range(date_str: str, start: str, end: str) -> bool:
    """Return True if date_str (ISO) falls within [start, end] (lexicographic compare)."""
    truncated = date_str[:10]
    return bool(truncated) and start <= truncated <= end


def _filter_releases(
    releases: list[dict],
    buyer: str | None,
    supplier: str | None,
    year: int | None,
) -> list[dict]:
    """Filter a list of raw releases by buyer name, supplier name, and/or year."""
    result = []
    buyer_lower = buyer.lower() if buyer else None
    supplier_lower = supplier.lower() if supplier else None

    for release in releases:
        if buyer_lower:
            name = (release.get("buyer") or {}).get("name") or ""
            # Also check parties
            if buyer_lower not in name.lower():
                parties = release.get("parties") or []
                party_names = " ".join(p.get("name") or "" for p in parties).lower()
                if buyer_lower not in party_names:
                    continue

        if supplier_lower:
            found = False
            for award in release.get("awards") or []:
                for s in award.get("suppliers") or []:
                    if supplier_lower in (s.get("name") or "").lower():
                        found = True
                        break
                if found:
                    break
            if not found:
                continue

        if year:
            date = release.get("date") or ""
            if not date.startswith(str(year)):
                continue

        result.append(release)

    return result
