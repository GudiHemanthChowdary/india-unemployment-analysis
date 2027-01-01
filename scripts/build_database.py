"""
Clean the raw PLFS tables and load them into a small SQLite database.

Every cleaning decision is written down twice: once as code you can read, and
once as a line in reports/cleaning_log.md, which this script generates.

Run:  python scripts/build_database.py
Out:  data/plfs.db  and  reports/cleaning_log.md
"""

import os
import re
import sqlite3
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
DB = os.path.join(ROOT, "data", "plfs.db")
REPORTS = os.path.join(ROOT, "reports")

LOG = []


def log(message):
    """Record one cleaning decision. Printed and saved to the report."""
    LOG.append(message)
    print(message)


# ---------------------------------------------------------------------------
# 1. The state dimension. Written by hand, because the source tables have no
#    consistent list of states and no region column.
# ---------------------------------------------------------------------------
# name as it appears in the cleaned data, region, is it a union territory, and
# can it be compared across years (see the Dadra/Daman note below)?
STATES = [
    ("Andhra Pradesh", "South", 0, 1),
    ("Arunachal Pradesh", "Northeast", 0, 1),
    ("Assam", "Northeast", 0, 1),
    ("Bihar", "East", 0, 1),
    ("Chhattisgarh", "Central", 0, 1),
    ("Delhi", "North", 1, 1),
    ("Goa", "West", 0, 1),
    ("Gujarat", "West", 0, 1),
    ("Haryana", "North", 0, 1),
    ("Himachal Pradesh", "North", 0, 1),
    ("Jharkhand", "East", 0, 1),
    ("Karnataka", "South", 0, 1),
    ("Kerala", "South", 0, 1),
    ("Madhya Pradesh", "Central", 0, 1),
    ("Maharashtra", "West", 0, 1),
    ("Manipur", "Northeast", 0, 1),
    ("Meghalaya", "Northeast", 0, 1),
    ("Mizoram", "Northeast", 0, 1),
    ("Nagaland", "Northeast", 0, 1),
    ("Odisha", "East", 0, 1),
    ("Punjab", "North", 0, 1),
    ("Rajasthan", "North", 0, 1),
    ("Sikkim", "Northeast", 0, 1),
    ("Tamil Nadu", "South", 0, 1),
    ("Telangana", "South", 0, 1),
    ("Tripura", "Northeast", 0, 1),
    ("Uttarakhand", "Central", 0, 1),
    ("Uttar Pradesh", "Central", 0, 1),
    ("West Bengal", "East", 0, 1),
    ("Andaman and Nicobar Islands", "South", 1, 1),
    ("Chandigarh", "North", 1, 1),
    ("Jammu and Kashmir", "North", 1, 1),
    ("Ladakh", "North", 1, 1),
    ("Lakshadweep", "South", 1, 1),
    ("Puducherry", "South", 1, 1),
    # The two small western UTs were merged into one in January 2020, so their
    # series break in the middle. They stay in the table but are flagged
    # "not comparable" and left out of cross-state comparisons.
    ("Dadra and Nagar Haveli", "West", 1, 0),
    ("Daman and Diu", "West", 1, 0),
    ("Dadra and Nagar Haveli and Daman and Diu", "West", 1, 0),
]

# Every spelling the raw files use for a state, mapped to one canonical name.
# Anything not listed here is reported and stops the build, so a new spelling
# can never slip through silently.
NAME_FIXES = {
    "Andaman and Nicobar Island": "Andaman and Nicobar Islands",
    "Andaman & Nicobar Islands": "Andaman and Nicobar Islands",
    "Andaman and Nicobar Islands": "Andaman and Nicobar Islands",
    "Jammu & Kashmir": "Jammu and Kashmir",
    "Jammu and Kashmir": "Jammu and Kashmir",
    "Dadra & Nagar Haveli": "Dadra and Nagar Haveli",
    "Dadra and Nagar Haveli": "Dadra and Nagar Haveli",
    # a typo in the 2018-23 table: Dadra and *Nicobar* Haveli does not exist
    "Dadra and Nicobar Haveli": "Dadra and Nagar Haveli",
    "Daman & Diu": "Daman and Diu",
    "Daman and Diu": "Daman and Diu",
    "Dadra and Nagar Haveli and Daman and Diu": "Dadra and Nagar Haveli and Daman and Diu",
    "TamilNadu": "Tamil Nadu",
    "Orissa": "Odisha",
    "Uttaranchal": "Uttarakhand",
}

# every canonical name maps to itself
NAME_FIXES.update({name: name for name, *_ in STATES})

NATIONAL_LABELS = {"all india", "all-india", "india"}


def clean_states(series):
    """Map every spelling to one canonical name; split off the All-India row."""
    names = series.astype(str).str.strip()
    unknown = sorted({n for n in names if n.lower() not in NATIONAL_LABELS} - set(NAME_FIXES))
    if unknown:
        raise SystemExit(f"Unknown state spellings in the data: {unknown}. Add them to NAME_FIXES.")
    return names.map(lambda n: "All India" if n.lower() in NATIONAL_LABELS else NAME_FIXES[n])


def find_column(frame, *tokens):
    """Return the one column whose name contains all the given pieces."""
    hits = [c for c in frame.columns if all(t in c for t in tokens)]
    if len(hits) != 1:
        raise SystemExit(f"Expected exactly one column containing {tokens}, found {hits}")
    return hits[0]


def to_number(series):
    """Turn '4.7' into 4.7, 'NA' into nothing, and remember the odd ones."""
    cleaned = series.astype(str).str.strip().str.replace("%", "", regex=False)
    numbers = pd.to_numeric(cleaned, errors="coerce")
    bad = series[numbers.isna() & cleaned.ne("") & ~cleaned.str.lower().isin(["na", "nan", "n.a."])]
    for value in sorted(set(bad.astype(str))):
        log(f"- value `{value}` is not a number -> treated as missing")
    return numbers


def read(name):
    path = os.path.join(RAW, f"{name}.csv")
    if not os.path.exists(path):
        raise SystemExit(f"Missing {path}. Run: python scripts/download_data.py")
    return pd.read_csv(path, dtype=str)


def melt_years(frame, state_col, year_columns):
    """Wide (one column per year) -> long (one row per state and year)."""
    tidy = frame.melt(
        id_vars=[state_col],
        value_vars=list(year_columns),
        var_name="year",
        value_name="value",
    )
    tidy["year"] = tidy["year"].map(year_columns)
    return tidy


def year_start(label):
    return int(label.split("-")[0])


# ---------------------------------------------------------------------------
# 2. The five fact tables, one small function each.
# ---------------------------------------------------------------------------
def build_unemployment():
    """Unemployment rate, all persons 15+, 2017-18 to 2023-24, from 3 tables."""
    frames = []

    a = read("ur_2017_2019")
    frames.append(
        melt_years(
            a,
            "state_ut",
            {
                "unemployment_rate___2017_18": "2017-18",
                "unemployment_rate___2018_19": "2018-19",
                "unemployment_rate___2019_20": "2019-20",
            },
        ).rename(columns={"state_ut": "state_raw"}).assign(source="ur_2017_2019")
    )

    b = read("ur_2018_2023")
    frames.append(
        melt_years(
            b,
            "states__uts",
            {f"_{y.replace('-', '_')}": y for y in ["2018-19", "2019-20", "2020-21", "2021-22", "2022-23"]},
        ).rename(columns={"states__uts": "state_raw"}).assign(source="ur_2018_2023")
    )

    c = read("ur_2023_24")
    frames.append(
        melt_years(c, "state_ut_wise", {"_2023_24": "2023-24"})
        .rename(columns={"state_ut_wise": "state_raw"})
        .assign(source="ur_2023_24")
    )

    combined = pd.concat(frames, ignore_index=True)
    combined["state"] = clean_states(combined["state_raw"])
    combined["ur"] = to_number(combined["value"])
    combined["year"] = combined["year"].astype(str)
    log(f"- unemployment rate: {len(combined)} rows read from 3 tables, {int(combined['ur'].isna().sum())} missing values")

    # The same state-year appears in two tables (2018-19 and 2019-20 overlap).
    # Check that the two official tables agree before dropping one copy.
    overlap = combined.dropna(subset=["ur"]).groupby(["state", "year"])["ur"].agg(["count", "min", "max"])
    overlap = overlap[overlap["count"] > 1]
    worst = (overlap["max"] - overlap["min"]).max()
    log(
        f"- unemployment rate: {len(overlap)} state-years appear in two tables; "
        f"largest disagreement between them is {worst:.2f} percentage points"
    )

    # When a state-year appears twice, keep the copy from the table that covers
    # five consecutive years, so the series does not switch source mid-way.
    priority = {"ur_2018_2023": 0, "ur_2017_2019": 1, "ur_2023_24": 2}
    combined["source_rank"] = combined["source"].map(priority)
    combined = combined.sort_values(["state", "year", "source_rank"])
    before = len(combined)
    combined = combined.drop_duplicates(subset=["state", "year"], keep="first")
    log(f"- unemployment rate: dropped {before - len(combined)} duplicate state-year rows")

    national = combined[combined["state"] == "All India"][["year", "ur"]].rename(columns={"ur": "ur_national"})
    states = combined[combined["state"] != "All India"][["state", "year", "ur"]]
    return states, national


def build_youth():
    frame = read("ur_youth_2018_2021")
    tidy = melt_years(
        frame,
        "states_uts",
        {
            find_column(frame, "2018_19"): "2018-19",
            find_column(frame, "2019_20"): "2019-20",
            find_column(frame, "2020_21"): "2020-21",
        },
    )
    tidy["state"] = clean_states(tidy["states_uts"])
    tidy["ur_youth"] = to_number(tidy["value"])
    log(f"- youth unemployment: {len(tidy)} rows, {int(tidy['ur_youth'].isna().sum())} missing values")
    national = tidy[tidy["state"] == "All India"][["year", "ur_youth"]].rename(columns={"ur_youth": "ur_youth_national"})
    return tidy[tidy["state"] != "All India"][["state", "year", "ur_youth"]], national


def build_graduates():
    frame = read("ur_graduate_2021_2023")
    tidy = melt_years(
        frame, "states_uts", {find_column(frame, "2021_22"): "2021-22", find_column(frame, "2022_23"): "2022-23"}
    )
    tidy["state"] = clean_states(tidy["states_uts"])
    tidy["ur_graduate"] = to_number(tidy["value"])
    log(f"- graduate unemployment: {len(tidy)} rows, {int(tidy['ur_graduate'].isna().sum())} missing values")
    national = tidy[tidy["state"] == "All India"][["year", "ur_graduate"]].rename(
        columns={"ur_graduate": "ur_graduate_national"}
    )
    return tidy[tidy["state"] != "All India"][["state", "year", "ur_graduate"]], national


def build_all_ages_check():
    """A second official table that uses a different age base. Used only to
    check that the age base does not move the numbers much."""
    frame = read("ur_all_ages_2019_2024")
    tidy = melt_years(
        frame,
        "state_ut",
        {f"_{y.replace('-', '_')}": y for y in ["2019-20", "2020-21", "2021-22", "2022-23", "2023-24"]},
    )
    tidy["state"] = clean_states(tidy["state_ut"])
    tidy["ur_all_ages"] = to_number(tidy["value"])
    tidy = tidy[tidy["state"] != "All India"][["state", "year", "ur_all_ages"]]
    return tidy


# ---------------------------------------------------------------------------
# 3. Load everything into SQLite.
# ---------------------------------------------------------------------------
SCHEMA_FILE = os.path.join(ROOT, "sql", "01_schema.sql")


def add_year_start(frame):
    frame = frame.copy()
    frame["year_start"] = frame["year"].map(year_start)
    return frame


def main():
    os.makedirs(REPORTS, exist_ok=True)
    log("## What the raw files looked like, and what we did about it\n")

    states = pd.DataFrame(STATES, columns=["state", "region", "is_union_territory", "comparable"])
    log(f"- state dimension built by hand: {len(states)} states and union territories, "
        f"{int(states['comparable'].sum())} of them comparable across years")

    unemployment, ur_national = build_unemployment()
    youth, youth_national = build_youth()
    graduates, grad_national = build_graduates()
    all_ages = build_all_ages_check()

    # Cross-check: do the two age bases (15+ and all ages) tell the same story?
    check = unemployment.merge(all_ages, on=["state", "year"])
    difference = (check["ur"] - check["ur_all_ages"]).abs()
    log(
        f"- age-base check: {len(check)} state-years have both a '15+' and an 'all ages' number; "
        f"they differ by {difference.mean():.2f} points on average and {difference.max():.2f} at most"
    )

    national = (
        ur_national.merge(youth_national, on="year", how="outer")
        .merge(grad_national, on="year", how="outer")
        .sort_values("year")
    )
    national = add_year_start(national)
    log(f"- national table: {len(national)} years, built from the 'All India' rows of the tables above")

    for frame in [unemployment, youth, graduates]:
        frame.drop(frame[frame["state"] == "All India"].index, inplace=True, errors="ignore")

    if os.path.exists(DB):
        os.remove(DB)
    connection = sqlite3.connect(DB)
    connection.executescript(open(SCHEMA_FILE).read())

    states.to_sql("states", connection, if_exists="append", index=False)
    add_year_start(unemployment)[["state", "year", "year_start", "ur"]].to_sql(
        "unemployment", connection, if_exists="append", index=False
    )
    add_year_start(youth)[["state", "year", "year_start", "ur_youth"]].to_sql(
        "youth_unemployment", connection, if_exists="append", index=False
    )
    add_year_start(graduates)[["state", "year", "year_start", "ur_graduate"]].to_sql(
        "graduate_unemployment", connection, if_exists="append", index=False
    )
    national[["year", "year_start", "ur_national", "ur_youth_national", "ur_graduate_national"]].to_sql(
        "national", connection, if_exists="append", index=False
    )

    connection.commit()

    print("\nRow counts in the database:")
    for table in ["states", "unemployment", "youth_unemployment", "graduate_unemployment", "national"]:
        count = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:22} {count:4d}")
        log(f"- `{table}`: {count} rows")
    connection.close()

    with open(os.path.join(REPORTS, "cleaning_log.md"), "w") as handle:
        handle.write("# Cleaning log\n\nGenerated by `scripts/build_database.py`.\n\n")
        handle.write("\n".join(LOG) + "\n")
    print(f"\nCleaning log written to {os.path.join('reports', 'cleaning_log.md')}")
    print(f"Database written to {DB}")


if __name__ == "__main__":
    sys.exit(main())
