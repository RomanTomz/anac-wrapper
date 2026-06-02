"""Constants and configuration for the ANAC OCDS client."""

# Swagger spec declares host=api.anticorruzione.it, but the live API is on dati.anticorruzione.it
# The /v1/1.0.0 path in the spec is wrong; the deployed base is /v1
BASE_URL = "https://dati.anticorruzione.it/opendata/ocds/api/v1"

# Browser-like headers required — the API WAF blocks non-browser User-Agent strings
DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}

DEFAULT_TIMEOUT = 60  # ANAC API can be slow; bulk /releases calls need extra headroom
DEFAULT_PAGE_SIZE = 100

# Releases fetched for in-memory buyer/supplier name search (API has no text-search endpoint)
# Keep this modest — the /releases endpoint is slow; users can increase limit in the UI
SEARCH_BATCH_SIZE = 100

# Italian procurement thresholds (2024, post-d.lgs. 36/2023 "Codice dei contratti")
THRESHOLDS: dict[str, float] = {
    "direct_award_goods_services": 140_000,
    "direct_award_works": 150_000,
    "eu_goods_services_sub_central": 221_000,
    "eu_works": 5_538_000,
}

# Flag contracts whose value falls within this percentage below a threshold
THRESHOLD_WINDOW_PCT = 0.10

# ANAC portal URL template for CIG drill-through
CIG_PORTAL_URL = "https://www.anticorruzione.it/-/contratto-{cig}"

# Bulk open-data download URLs (updated monthly by ANAC)
BULK_DATASETS: dict[str, str] = {
    "aggiudicazioni": (
        "https://dati.anticorruzione.it/opendata/download/dataset/"
        "aggiudicazioni/filesystem/aggiudicazioni_csv.zip"
    ),
    "aggiudicatari": (
        "https://dati.anticorruzione.it/opendata/download/dataset/"
        "aggiudicatari/filesystem/aggiudicatari_csv.zip"
    ),
}

# Local cache directory for bulk downloads (~/.anac_ocds/cache by default)
BULK_CACHE_DIR = "~/.anac_ocds/cache"

# Re-download bulk files after this many days
BULK_CACHE_MAX_AGE_DAYS = 7

# Maximum concurrent requests when fetching individual OCID releases
OCID_FETCH_WORKERS = 10
