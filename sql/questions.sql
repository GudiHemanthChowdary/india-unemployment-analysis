-- Nine questions about India's unemployment data, written as SQL.
--
-- Each block starts with a line "-- Qn | the question in plain English".
-- scripts/analyse.py reads this file, runs every block against data/plfs.db,
-- and then answers the same question again in pandas, so the two can be
-- compared side by side.
--
-- Tables (see sql/01_schema.sql):
--   states                state, region, is_union_territory, comparable
--   unemployment          state, year, year_start, ur
--   youth_unemployment    state, year, year_start, ur_youth
--   graduate_unemployment state, year, year_start, ur_graduate
--   national              year, year_start, ur_national, ur_youth_national,
--                         ur_graduate_national

-- Q1 | How did India's unemployment rate change from 2017-18 to 2023-24?
-- Simplest possible query: one table, no join, just sorted by time.
-- ORDER BY year_start (2017, 2018, ...) rather than by the text label
-- '2017-18'. Text sorting happens to work for these labels, but it breaks the
-- moment a label is written differently, so the table stores the year as a
-- number as well.
SELECT year,
       ur_national AS unemployment_rate
FROM national
ORDER BY year_start;

-- Q2 | Which states had the highest and lowest unemployment in 2023-24?
-- A join to the state table brings in the region, and the comparable flag
-- leaves out the three units whose borders changed in 2020.
SELECT s.state,
       s.region,
       u.ur AS unemployment_rate
FROM unemployment u
JOIN states s ON s.state = u.state
WHERE u.year = '2023-24'
  AND s.comparable = 1
ORDER BY u.ur DESC;

-- Q3 | Which states fell the most between 2019-20 and 2023-24?
-- A self-join: the same table is joined to itself, once for the starting year
-- and once for the ending year, with the state as the key. This is the
-- clearest way to put two years side by side in one row.
WITH before AS (
    SELECT u.state, u.ur AS ur_2019_20
    FROM unemployment u
    JOIN states s ON s.state = u.state
    WHERE u.year = '2019-20' AND s.comparable = 1
)
SELECT a.state,
       b.ur_2019_20,
       a.ur                                        AS ur_2023_24,
       ROUND(a.ur - b.ur_2019_20, 2)               AS change_points
FROM unemployment a
JOIN before b   ON b.state = a.state
JOIN states s   ON s.state = a.state
WHERE a.year = '2023-24'
  AND b.ur_2019_20 IS NOT NULL
ORDER BY change_points;

-- Q4 | Is the average across states the same as the official national rate?
-- GROUP BY with an aggregate, joined to the published national number.
-- They differ, and the reason is worth understanding: the national rate is
-- weighted by population, a plain average of 35 states is not.
SELECT n.year,
       n.ur_national                       AS official_national_rate,
       ROUND(AVG(u.ur), 2)                 AS plain_average_of_states,
       COUNT(u.state)                      AS states_counted
FROM national n
JOIN unemployment u ON u.year = n.year
JOIN states s       ON s.state = u.state AND s.comparable = 1
WHERE u.ur IS NOT NULL
GROUP BY n.year, n.ur_national
ORDER BY n.year_start;

-- Q5 | How much worse is unemployment for graduates than for everyone else?
-- An inner join on (state, year): the two tables only meet where both exist.
SELECT g.state,
       s.region,
       u.ur                                        AS ur_all_persons,
       g.ur_graduate                               AS ur_graduates,
       ROUND(g.ur_graduate - u.ur, 2)              AS gap_points,
       ROUND(g.ur_graduate / u.ur, 2)              AS times_the_state_rate
FROM graduate_unemployment g
JOIN unemployment u ON u.state = g.state AND u.year = g.year
JOIN states s       ON s.state = g.state
WHERE g.year = '2022-23'
  AND s.comparable = 1
ORDER BY gap_points DESC;

-- Q6 | How many times higher is youth unemployment than overall unemployment?
SELECT y.state,
       y.ur_youth                                  AS ur_youth_15_29,
       u.ur                                        AS ur_all_persons,
       ROUND(y.ur_youth / u.ur, 2)                 AS ratio
FROM youth_unemployment y
JOIN unemployment u ON u.state = y.state AND u.year = y.year
JOIN states s       ON s.state = y.state
WHERE y.year = '2020-21'
  AND s.comparable = 1
ORDER BY ratio DESC;

-- Q7 | Which region has the highest unemployment, and how many states does it have?
-- GROUP BY plus HAVING: HAVING filters groups, WHERE filters rows.
-- HAVING COUNT(*) >= 3 keeps the summary away from regions with one or two
-- states, where an average is just that state.
SELECT s.region,
       COUNT(*)                AS states,
       ROUND(AVG(u.ur), 2)     AS average_ur
FROM unemployment u
JOIN states s ON s.state = u.state
WHERE u.year = '2023-24'
  AND s.comparable = 1
GROUP BY s.region
HAVING COUNT(*) >= 3
ORDER BY average_ur DESC;

-- Q8 | Where does each state rank inside its own region?
-- RANK with PARTITION BY: a separate ranking per region.
SELECT region, state, ur, rank_in_region
FROM (
    SELECT s.region,
           u.state,
           u.ur,
           RANK() OVER (PARTITION BY s.region ORDER BY u.ur DESC) AS rank_in_region
    FROM unemployment u
    JOIN states s ON s.state = u.state
    WHERE u.year = '2023-24'
      AND s.comparable = 1
)
ORDER BY region, rank_in_region;

-- Q9 | What does each state's three-year moving average look like?
-- A window that looks backwards: ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
-- averages this year and the two before it, smoothing the Covid spike.
SELECT u.state,
       u.year,
       u.ur,
       ROUND(AVG(u.ur) OVER (
           PARTITION BY u.state
           ORDER BY u.year_start
           ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
       ), 2) AS ur_3yr_average
FROM unemployment u
JOIN states s ON s.state = u.state
WHERE s.comparable = 1
ORDER BY u.state, u.year_start;

-- Q10 | How did the national rate move from one year to the next?
-- LAG looks at the previous row, which is the usual way to get a year-on-year
-- change without a self-join.
SELECT year,
       ur_national,
       LAG(ur_national) OVER (ORDER BY year_start)                     AS previous_year,
       ROUND(ur_national - LAG(ur_national) OVER (ORDER BY year_start), 2) AS change_points
FROM national
ORDER BY year_start;
