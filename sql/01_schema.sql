-- The database, table by table. Run by scripts/build_database.py.
-- One dimension table (states) and four fact tables.

DROP TABLE IF EXISTS states;
CREATE TABLE states (
    state              TEXT PRIMARY KEY,   -- one spelling per state, decided in the build script
    region             TEXT NOT NULL,      -- North / South / East / West / Central / Northeast
    is_union_territory INTEGER NOT NULL,   -- 1 for union territories, 0 for states
    comparable         INTEGER NOT NULL    -- 0 where borders changed in 2020, so the series breaks
);

DROP TABLE IF EXISTS unemployment;
CREATE TABLE unemployment (
    state      TEXT NOT NULL REFERENCES states(state),
    year       TEXT NOT NULL,        -- PLFS year label, e.g. '2022-23'
    year_start INTEGER NOT NULL,     -- 2022, so rows sort in the right order
    ur         REAL,                 -- unemployment rate, per cent, persons 15 and above
    PRIMARY KEY (state, year)
);

DROP TABLE IF EXISTS youth_unemployment;
CREATE TABLE youth_unemployment (
    state      TEXT NOT NULL REFERENCES states(state),
    year       TEXT NOT NULL,
    year_start INTEGER NOT NULL,
    ur_youth   REAL,                 -- unemployment rate, per cent, ages 15-29
    PRIMARY KEY (state, year)
);

DROP TABLE IF EXISTS graduate_unemployment;
CREATE TABLE graduate_unemployment (
    state       TEXT NOT NULL REFERENCES states(state),
    year        TEXT NOT NULL,
    year_start  INTEGER NOT NULL,
    ur_graduate REAL,                -- unemployment rate, per cent, graduates aged 15+
    PRIMARY KEY (state, year)
);

DROP TABLE IF EXISTS national;
CREATE TABLE national (
    year                 TEXT PRIMARY KEY,
    year_start           INTEGER NOT NULL,
    ur_national          REAL,
    ur_youth_national    REAL,
    ur_graduate_national REAL
);
