"""
Download the raw PLFS tables from the Open Government Data (OGD) platform.

The data is the Periodic Labour Force Survey (PLFS), published by the Ministry
of Statistics and Programme Implementation (MoSPI) and republished on
data.gov.in as CSV/JSON resources. Licence: Government Open Data License - India
(GODL). No login is needed.

Usage:
    python scripts/download_data.py

The script writes one CSV per source table into data/raw/ and prints what it
got. It uses the public sample API key that data.gov.in documents in its own
API docs; if that key is ever rate-limited, set your own:
    export DATA_GOV_IN_API_KEY=xxxxxxxx
(every registered data.gov.in account gets a free key).
"""

import csv
import json
import os
import subprocess
import sys
import time

API = "https://api.data.gov.in/resource/{rid}"
KEY = os.environ.get(
    "DATA_GOV_IN_API_KEY",
    "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b",
)

# name -> (resource id on data.gov.in, what the table holds)
SOURCES = {
    "ur_2017_2019": (
        "de22ed1d-01cb-47f7-a79c-5169edd454af",
        "Unemployment rate and worker population ratio by state, 2017-18 to 2019-20, persons 15+",
    ),
    "ur_2018_2023": (
        "6125ca5b-8c2c-4004-b259-e6a196563670",
        "Unemployment rate by state, 2018-19 to 2022-23, persons 15+",
    ),
    "ur_2023_24": (
        "c4a45f4d-ff73-420e-8ff3-77e1500ddd15",
        "Unemployment rate by state, 2023-24, persons 15+",
    ),
    "ur_all_ages_2019_2024": (
        "302a4e58-b2e0-46c8-a40e-154392a9c5d9",
        "Unemployment rate by state, 2019-20 to 2023-24, all ages (used only to cross-check)",
    ),
    "ur_youth_2018_2021": (
        "391ae5a3-6153-4712-949c-5e64c8d12c42",
        "Unemployment rate for youth aged 15-29 by state, 2018-19 to 2020-21",
    ),
    "ur_graduate_2021_2023": (
        "e5b41601-1f74-459a-9147-ebac027e6013",
        "Unemployment rate for graduates aged 15+ by state, 2021-22 and 2022-23",
    ),
}

PAGE = 10          # the API never returns more than 10 records per call
RAW_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "raw")


def get(url):
    """Fetch a URL with curl. (urllib is fine too, but curl is everywhere and shows real errors.)"""
    result = subprocess.run(
        ["curl", "-sS", "-L", "--max-time", "40", url],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"curl failed: {result.stderr.strip()[:300]}")
    return result.stdout


def fetch_page(url, attempts=6):
    """One page, retried patiently: the shared sample key is rate limited."""
    for attempt in range(attempts):
        payload = json.loads(get(url))
        if "error" not in payload:
            return payload
        wait = 15 * (attempt + 1)
        print(f"    {payload['error']} - waiting {wait}s", flush=True)
        time.sleep(wait)
    raise SystemExit(
        "The API kept refusing requests. Register a free key at data.gov.in and set "
        "DATA_GOV_IN_API_KEY, then run this script again."
    )


def fetch_resource(rid):
    """Page through one data.gov.in resource and return all records."""
    records, offset, total = [], 0, None
    while True:
        url = f"{API.format(rid=rid)}?api-key={KEY}&format=json&limit={PAGE}&offset={offset}"
        payload = fetch_page(url)
        page = payload.get("records", [])
        total = payload.get("total", 0)
        records.extend(page)
        offset += PAGE
        if not page or offset >= total:
            break
        time.sleep(3)  # be polite to a free public API
    return total, records


def write_csv(path, records):
    columns = []
    for record in records:
        for key in record:
            if key not in columns:
                columns.append(key)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


def main():
    force = "--force" in sys.argv
    os.makedirs(RAW_DIR, exist_ok=True)
    print(f"Writing raw tables to {RAW_DIR}\n")
    print(f"{'table':26} {'rows':>5} {'expected':>9}  source id")
    for name, (rid, description) in SOURCES.items():
        path = os.path.join(RAW_DIR, f"{name}.csv")
        if os.path.exists(path) and os.path.getsize(path) > 50 and not force:
            rows = sum(1 for _ in open(path)) - 1
            print(f"{name:26} {rows:5d} {'kept':>9}  already downloaded (use --force to refetch)")
            continue
        total, records = fetch_resource(rid)
        write_csv(os.path.join(RAW_DIR, f"{name}.csv"), records)
        flag = "" if total == len(records) else "  <-- short read!"
        print(f"{name:26} {len(records):5d} {total:9d}  {rid}{flag}")
    print("\nDone. Next: python scripts/build_database.py")


if __name__ == "__main__":
    sys.exit(main())
