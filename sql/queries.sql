-- UrbanPulse KG - analytical SQL queries.
-- Each query starts with "-- name: <id>" and a one-line question.
-- Run all of them: python src/04_sql_queries.py  (results -> reports/sql_results.md)

-- name: q1_poverty_ranking_2024
-- Q: Which regions had the highest poverty rate in 2024 and how far are they from the national level?
SELECT r.name_en AS region,
       ROUND(f.value, 1) AS poverty_2024,
       ROUND(f.value - n.value, 1) AS diff_vs_country,
       RANK() OVER (ORDER BY f.value DESC) AS rank_poorest
FROM fact_regional f
JOIN dim_region r    ON r.region_id = f.region_id
JOIN dim_indicator i ON i.indicator_id = f.indicator_id
JOIN fact_regional n ON n.year = f.year AND n.indicator_id = f.indicator_id
                     AND n.region_id = (SELECT region_id FROM dim_region WHERE code = 'KGZ')
WHERE i.code = 'poverty_rate' AND f.year = 2024 AND r.region_type <> 'country'
ORDER BY poverty_2024 DESC;

-- name: q2_poverty_change_lag
-- Q: Year-to-year change of poverty per region (window function LAG), last 4 years.
SELECT region, year, ROUND(value, 1) AS poverty,
       ROUND(value - LAG(value) OVER (PARTITION BY region ORDER BY year), 1) AS change_pp
FROM v_regional_long
WHERE indicator = 'poverty_rate' AND region_type <> 'country' AND year BETWEEN 2020 AND 2024
ORDER BY region, year;

-- name: q3_wage_gap
-- Q: How big is the wage gap between the richest and the poorest region, by year?
SELECT year,
       MAX(value) AS max_wage, MIN(value) AS min_wage,
       ROUND(MAX(value) * 1.0 / MIN(value), 2) AS max_to_min_ratio
FROM v_regional_long
WHERE indicator = 'avg_wage' AND region_type <> 'country' AND year BETWEEN 2013 AND 2024
GROUP BY year
ORDER BY year;

-- name: q4_grp_vs_poverty_2024
-- Q: Do richer regions (GRP per capita) have lower poverty? (side by side, 2024)
SELECT region_code, region,
       ROUND(grp_per_capita, 1) AS grp_pc_thous_som,
       ROUND(avg_wage, 0) AS avg_wage_som,
       ROUND(poverty_rate, 1) AS poverty_pct,
       ROUND(grp_share_agri, 1) AS agri_share_pct
FROM v_panel_core
WHERE year = 2024
ORDER BY grp_per_capita DESC;

-- name: q5_economy_structure
-- Q: Dominant GRP sector of each region in 2024 (largest share among the tracked sectors).
WITH s AS (
    SELECT region, indicator, value,
           ROW_NUMBER() OVER (PARTITION BY region ORDER BY value DESC) AS rn
    FROM v_regional_long
    WHERE indicator LIKE 'grp_share_%' AND year = 2024
)
SELECT region, REPLACE(indicator, 'grp_share_', '') AS top_sector, ROUND(value, 1) AS share_pct
FROM s WHERE rn = 1
ORDER BY share_pct DESC;

-- name: q6_poverty_and_remittances
-- Q: National poverty vs remittances (% of GDP, World Bank) - joins the two sources by year.
SELECT f.year,
       ROUND(f.value, 1) AS poverty_kgz,
       ROUND(MAX(CASE WHEN i2.code = 'remittances_gdp' THEN n.value END), 1) AS remittances_pct_gdp,
       ROUND(MAX(CASE WHEN i2.code = 'inflation_cpi'   THEN n.value END), 1) AS inflation_pct
FROM fact_regional f
JOIN dim_indicator i  ON i.indicator_id = f.indicator_id AND i.code = 'poverty_rate'
JOIN dim_region r     ON r.region_id = f.region_id AND r.code = 'KGZ'
LEFT JOIN fact_national n ON n.year = f.year
LEFT JOIN dim_indicator i2 ON i2.indicator_id = n.indicator_id
WHERE f.year BETWEEN 2013 AND 2024
GROUP BY f.year, f.value
ORDER BY f.year;

-- name: q7_real_wage_growth_avg
-- Q: Average real wage growth 2014-2024 per region (deflated by the regional CPI).
SELECT region, ROUND(AVG(value), 2) AS avg_real_wage_growth_pct,
       ROUND(MIN(value), 1) AS worst_year_pct, ROUND(MAX(value), 1) AS best_year_pct
FROM v_regional_long
WHERE indicator = 'real_wage_growth' AND year BETWEEN 2014 AND 2024 AND region_type <> 'country'
GROUP BY region
ORDER BY avg_real_wage_growth_pct DESC;

-- name: q8_data_coverage
-- Q: Data quality - how many region-year values does each indicator have in 2013-2024 (max 108)?
SELECT i.code AS indicator, s.code AS source, COUNT(*) AS n_values,
       MIN(f.year) AS first_year, MAX(f.year) AS last_year,
       SUM(f.is_preliminary) AS n_preliminary
FROM fact_regional f
JOIN dim_indicator i ON i.indicator_id = f.indicator_id
JOIN dim_source s    ON s.source_id = i.source_id
JOIN dim_region r    ON r.region_id = f.region_id
WHERE r.region_type <> 'country' AND f.year BETWEEN 2013 AND 2024
GROUP BY i.code, s.code
ORDER BY n_values, indicator;

-- name: q9_provenance
-- Q: Which raw files does the database come from (source, file, checksum)?
SELECT s.code AS source, rf.path, rf.bytes, SUBSTR(rf.sha256, 1, 12) AS sha256_12
FROM raw_file rf JOIN dim_source s ON s.source_id = rf.source_id
ORDER BY s.code, rf.path;
