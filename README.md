# India's unemployment rate, 2017-18 to 2023-24

A small end-to-end analysis of official Indian labour data: download, clean, load
into SQLite, answer ten questions in SQL and in pandas, and draw five charts.

The question I started with: **does having a degree actually help you get a job in
India?** The data says no, not in the way you would expect.

Everything here is reproducible from three scripts, and the raw files are committed,
so the analysis runs without touching the internet.

---

## The three findings

**1. Unemployment in India halved, and that is the least interesting number.**
The national rate fell from **6.0% in 2017-18 to 3.2% in 2023-24**. But look at who
is inside that average: youth unemployment (ages 15-29) was **12.9% in 2020-21**, and
in the median state a young person is **3.2 times** as likely to be unemployed as the
state average. A single all-ages rate hides that: it averages a 12.9% youth rate
together with a much lower rate for everyone older.

**2. Graduates are the most unemployed group in the country, in every single state.**
In 2022-23 the national unemployment rate for graduates was **13.4%**, against **3.2%**
for all workers: about **4 times** higher. In all **35** comparable states and union
territories, graduates had a higher unemployment rate than the state average. The gap
is widest in small union territories: **Andaman and Nicobar Islands** (33.0% for
graduates vs 9.7% overall, a 23.3 point gap), **Ladakh** (26.5% vs 6.1%) and
**Andhra Pradesh** (24.0% vs 4.1%). Measured as a multiple, **Assam** is the extreme:
14.9% for graduates against 1.7% overall, **8.8 times** the state rate.

**3. The country is not one labour market: the south averages 6.3%, the east 2.5%.**
In 2023-24 the average across the eight southern states and union territories was
**6.33%**, against **2.48%** across the four eastern states. Unemployment fell in
**28 of 35** states between 2019-20 and 2023-24, but it rose in 7 of them, most in
**Ladakh (+5.0 points)** and **Meghalaya (+3.5)**. The highest rates in 2023-24 were
**Lakshadweep (11.9%)**, **Andaman and Nicobar Islands (11.8%)**, **Goa (8.5%)** and
**Kerala (7.2%)**; the lowest were **Madhya Pradesh (1.0%)**, **Gujarat (1.1%)** and
**Jharkhand (1.3%)**.

One caution that matters for reading finding 3: **Nagaland's rate fell 18.6 points**
(25.7% to 7.1%) in four years. That is a survey-sample story in a state of 2 million
people, not a jobs miracle, and it is the reason the smallest states should be read
with care.

---

## How to run it

```bash
pip install -r requirements.txt

python scripts/download_data.py     # writes data/raw/*.csv (skips files already there)
python scripts/build_database.py    # cleans, builds data/plfs.db, writes reports/cleaning_log.md
python scripts/analyse.py           # runs sql/questions.sql, checks it against pandas, writes charts/
```

`download_data.py` needs `curl` and an internet connection. The raw CSVs are committed,
so you can skip it and go straight to `build_database.py`.

---

## The data

| | |
|---|---|
| What | Periodic Labour Force Survey (PLFS), usual status (ps+ss), annual |
| Who publishes it | Ministry of Statistics and Programme Implementation (MoSPI), Government of India |
| Where I got it | the tables as republished on [data.gov.in](https://www.data.gov.in), downloaded through its public API |
| Licence | Government Open Data License - India (GODL) |
| Coverage | 2017-18 to 2023-24, 38 states and union territories (35 comparable across all years) |
| Size | about 440 state-year rows across three fact tables, plus a seven-row national table |

The six source tables, with their data.gov.in resource IDs, are listed at the top of
`scripts/download_data.py`:

- `de22ed1d-…` unemployment rate by state, 2017-18 to 2019-20
- `6125ca5b-…` unemployment rate by state, 2018-19 to 2022-23
- `c4a45f4d-…` unemployment rate by state, 2023-24
- `391ae5a3-…` unemployment rate for youth aged 15-29, 2018-19 to 2020-21
- `e5b41601-…` unemployment rate for graduates aged 15+, 2021-22 and 2022-23

These are parliamentary answers that quote PLFS, so each table covers a different
set of years. Joining them into one panel is the real work of the project.

### What was wrong with the raw files

The cleaning is visible in code (`scripts/build_database.py`) and in a generated
report (`reports/cleaning_log.md`). In short:

- **One value was not a number at all.** Andaman and Nicobar's 2017-18 unemployment
  rate is stored as `15./8`. It is treated as missing.
- **Missing values are the text `NA`**, not empty cells, so `pandas` reads whole
  columns as text until you convert them.
- **The same state is spelled differently in different tables:** `Andaman and Nicobar
  Island`, `Andaman and Nicobar Islands`, `Andaman & Nicobar Islands`; `Jammu & Kashmir`
  and `Jammu and Kashmir`; `Daman & Diu` and `Daman and Diu`; and one table contains
  `Dadra and Nicobar Haveli`, which is not a place - it should be `Dadra and Nagar
  Haveli`. Every spelling is mapped to one canonical name, and the build stops if a
  new spelling appears.
- **The All-India row is mixed in with the states**, sometimes labelled `All India`,
  sometimes `All-India`. It is split off into its own table, otherwise it would be
  averaged in with the states.
- **Two states were merged into one union territory in 2020** (Dadra and Nagar Haveli
  with Daman and Diu), so their series breaks mid-panel. They are kept in the
  database but flagged `comparable = 0` and left out of state comparisons.
- **The same state-year appears in two tables** (2018-19 and 2019-20 overlap). Both
  copies were kept long enough to check them: across 75 overlapping state-years the
  largest disagreement is **0.00 percentage points**.
- **Two official tables use different age bases** (15+ and "all ages"). Across the 183
  state-years where both exist, they differ by **0.02 points on average and 0.40 at
  most**, so the panel uses the 15+ table and this is not a problem - but it is worth
  knowing that it could have been.

---

## The five charts

**1. The national trend.** Unemployment for all workers, for youth, and for graduates.
![National unemployment for all workers, youth and graduates](charts/01_national_trend.png)

**2. Every state ranked, 2023-24.** Coloured by region.
![Unemployment rate by state and union territory, 2023-24](charts/02_state_ranking_2023_24.png)

**3. Graduates against everyone else, 2022-23.** One dot per state; the dashed line is
where graduates would sit if they did no worse than other workers. Every dot is above it.
![Graduate unemployment against overall unemployment by state](charts/03_graduates_vs_all.png)

**4. Change since 2019-20.** Green where unemployment fell, red where it rose.
![Change in unemployment rate by state, 2019-20 to 2023-24](charts/04_change_2019_to_2024.png)

**5. The whole panel.** 35 states and union territories by 7 years; white cells are
years with no published figure.
![Heatmap of unemployment rate by state and year](charts/05_heatmap_state_year.png)

## What this data cannot tell you

- **It cannot tell you about job quality.** PLFS "usual status" counts anyone who
  worked for at least 30 days in the year, including unpaid family work and casual
  daily work. A state can have low unemployment and still have very bad jobs.
- **It cannot separate degrees.** "Graduate" is one bucket. It cannot tell you whether
  a BCA, a B.Tech and a BA face the same market.
- **It cannot tell you why.** These are rates, not causes. The fact that graduates have
  higher unemployment could mean employers are picky, that graduates will not take
  manual work, that they search longer for better jobs, or all three at once.
- **It cannot be read at district or city level.** State averages hide enormous
  differences inside a state.
- **It cannot be compared across the smallest states without care.** Lakshadweep,
  Nagaland and the Andaman and Nicobar Islands have small samples and their rates jump
  from year to year.
- **It cannot give you a margin of error**, because the published tables do not carry
  confidence intervals. A 0.3 point move in a small state means nothing.
- **It cannot average cleanly.** The plain average of the 35 comparable states in
  2023-24 is **4.54%**; the official national rate is **3.2%**. The gap exists because
  the national number is weighted by population, and the big states (Uttar Pradesh,
  Bihar, Madhya Pradesh) have low rates while small union territories have high ones.
  This is why Q4 exists.

---

## A note on AI help

I built this project with an AI assistant. It wrote the first draft of the three
scripts, the SQL and the charts, and I chose the dataset and the ten questions. I ran
every step myself, read the output, checked the numbers in this README against the
tables in `data/raw`, and worked through `WALKTHROUGH.md` until I could explain each
line. If you are reviewing this, the walkthrough is the honest test of that claim.

---

## Layout

```
india-unemployment-analysis/
├── data/
│   ├── raw/                  ten source CSVs, exactly as downloaded
│   └── plfs.db               the SQLite database the scripts build
├── scripts/
│   ├── download_data.py      downloads the tables from data.gov.in
│   ├── build_database.py     cleans the CSVs and loads SQLite
│   └── analyse.py            runs the SQL, repeats it in pandas, draws the charts
├── sql/
│   ├── 01_schema.sql         the tables, with a comment on each column
│   └── questions.sql         the ten questions, in SQL, with comments
├── charts/                   five PNGs
├── reports/
│   ├── cleaning_log.md       what the cleaning did, generated by the build
│   └── results.md            every query result, generated by the analysis
├── WALKTHROUGH.md            file by file, the SQL, the pandas, and interview questions
├── requirements.txt
└── README.md
```
