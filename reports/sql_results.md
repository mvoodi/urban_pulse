# SQL query results

Database: `db\urbanpulse.db`; queries: `sql/queries.sql`.


## q1_poverty_ranking_2024

**Which regions had the highest poverty rate in 2024 and how far are they from the national level?**

```sql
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
```

| region            |   poverty_2024 |   diff_vs_country |   rank_poorest |
|:------------------|---------------:|------------------:|---------------:|
| Batken oblast     |           44   |              18.3 |              1 |
| Naryn oblast      |           36   |              10.3 |              2 |
| Jalal-Abad oblast |           32.9 |               7.2 |              3 |
| Issyk-Kul oblast  |           28.3 |               2.7 |              4 |
| Bishkek city      |           23.4 |              -2.3 |              5 |
| Chui oblast       |           21.7 |              -4   |              6 |
| Talas oblast      |           19.9 |              -5.8 |              7 |
| Osh oblast        |           19.8 |              -5.9 |              8 |
| Osh city          |            7.6 |             -18.1 |              9 |


## q2_poverty_change_lag

**Year-to-year change of poverty per region (window function LAG), last 4 years.**

```sql
-- Q: Year-to-year change of poverty per region (window function LAG), last 4 years.
SELECT region, year, ROUND(value, 1) AS poverty,
       ROUND(value - LAG(value) OVER (PARTITION BY region ORDER BY year), 1) AS change_pp
FROM v_regional_long
WHERE indicator = 'poverty_rate' AND region_type <> 'country' AND year BETWEEN 2020 AND 2024
ORDER BY region, year;
```

| region            |   year |   poverty |   change_pp |
|:------------------|-------:|----------:|------------:|
| Batken oblast     |   2020 |      34.7 |       nan   |
| Batken oblast     |   2021 |      40.7 |         6   |
| Batken oblast     |   2022 |      48.5 |         7.8 |
| Batken oblast     |   2023 |      48.1 |        -0.4 |
| Batken oblast     |   2024 |      44   |        -4.1 |
| Bishkek city      |   2020 |      16.8 |       nan   |
| Bishkek city      |   2021 |      35.8 |        19   |
| Bishkek city      |   2022 |      35.7 |        -0.1 |
| Bishkek city      |   2023 |      32.4 |        -3.3 |
| Bishkek city      |   2024 |      23.4 |        -9   |
| Chui oblast       |   2020 |      25.4 |       nan   |
| Chui oblast       |   2021 |      27   |         1.6 |
| Chui oblast       |   2022 |      26.1 |        -0.9 |
| Chui oblast       |   2023 |      26.6 |         0.5 |
| Chui oblast       |   2024 |      21.7 |        -4.9 |
| Issyk-Kul oblast  |   2020 |      27.9 |       nan   |
| Issyk-Kul oblast  |   2021 |      38.1 |        10.2 |
| Issyk-Kul oblast  |   2022 |      31.2 |        -6.9 |
| Issyk-Kul oblast  |   2023 |      30.9 |        -0.4 |
| Issyk-Kul oblast  |   2024 |      28.3 |        -2.5 |
| Jalal-Abad oblast |   2020 |      37.2 |       nan   |
| Jalal-Abad oblast |   2021 |      43.2 |         6   |
| Jalal-Abad oblast |   2022 |      47.1 |         3.9 |
| Jalal-Abad oblast |   2023 |      36.1 |       -11.1 |
| Jalal-Abad oblast |   2024 |      32.9 |        -3.1 |
| Naryn oblast      |   2020 |      36.8 |       nan   |
| Naryn oblast      |   2021 |      39.2 |         2.4 |
| Naryn oblast      |   2022 |      42   |         2.9 |
| Naryn oblast      |   2023 |      38.1 |        -4   |
| Naryn oblast      |   2024 |      36   |        -2.1 |
| Osh city          |   2020 |      14.7 |       nan   |
| Osh city          |   2021 |      28.6 |        13.9 |
| Osh city          |   2022 |      26.6 |        -2   |
| Osh city          |   2023 |      13.9 |       -12.7 |
| Osh city          |   2024 |       7.6 |        -6.2 |
| Osh oblast        |   2020 |      18.8 |       nan   |
| Osh oblast        |   2021 |      23.8 |         5   |
| Osh oblast        |   2022 |      19.9 |        -3.8 |
| Osh oblast        |   2023 |      20.4 |         0.5 |
| Osh oblast        |   2024 |      19.8 |        -0.6 |
| Talas oblast      |   2020 |      12.5 |       nan   |
| Talas oblast      |   2021 |      23.5 |        11   |
| Talas oblast      |   2022 |      23.9 |         0.4 |
| Talas oblast      |   2023 |      23.2 |        -0.7 |
| Talas oblast      |   2024 |      19.9 |        -3.3 |


## q3_wage_gap

**How big is the wage gap between the richest and the poorest region, by year?**

```sql
-- Q: How big is the wage gap between the richest and the poorest region, by year?
SELECT year,
       MAX(value) AS max_wage, MIN(value) AS min_wage,
       ROUND(MAX(value) * 1.0 / MIN(value), 2) AS max_to_min_ratio
FROM v_regional_long
WHERE indicator = 'avg_wage' AND region_type <> 'country' AND year BETWEEN 2013 AND 2024
GROUP BY year
ORDER BY year;
```

|   year |   max_wage |   min_wage |   max_to_min_ratio |
|-------:|-----------:|-----------:|-------------------:|
|   2013 |    15506.9 |     7746.5 |               2    |
|   2014 |    17192   |     8141   |               2.11 |
|   2015 |    17979   |     8708   |               2.06 |
|   2016 |    19800   |     9950   |               1.99 |
|   2017 |    21543   |    10180   |               2.12 |
|   2018 |    21397   |    10307   |               2.08 |
|   2019 |    22207.6 |    11368   |               1.95 |
|   2020 |    26860   |    12712   |               2.11 |
|   2021 |    30172.1 |    12556.6 |               2.4  |
|   2022 |    34669   |    19762   |               1.75 |
|   2023 |    38743   |    23134   |               1.67 |
|   2024 |    44074   |    25200   |               1.75 |


## q4_grp_vs_poverty_2024

**Do richer regions (GRP per capita) have lower poverty? (side by side, 2024)**

```sql
-- Q: Do richer regions (GRP per capita) have lower poverty? (side by side, 2024)
SELECT region_code, region,
       ROUND(grp_per_capita, 1) AS grp_pc_thous_som,
       ROUND(avg_wage, 0) AS avg_wage_som,
       ROUND(poverty_rate, 1) AS poverty_pct,
       ROUND(grp_share_agri, 1) AS agri_share_pct
FROM v_panel_core
WHERE year = 2024
ORDER BY grp_per_capita DESC;
```

| region_code   | region            |   grp_pc_thous_som |   avg_wage_som |   poverty_pct |   agri_share_pct |
|:--------------|:------------------|-------------------:|---------------:|--------------:|-----------------:|
| BIS           | Bishkek city      |              568.7 |          44074 |          23.4 |              0.4 |
| ISS           | Issyk-Kul oblast  |              244.3 |          41084 |          28.3 |             13.2 |
| CHU           | Chui oblast       |              212.6 |          27819 |          21.7 |             17.8 |
| TAL           | Talas oblast      |              193.5 |          34068 |          19.9 |             19.7 |
| OSC           | Osh city          |              189.8 |          30039 |           7.6 |              1   |
| NAR           | Naryn oblast      |              129.9 |          35205 |          36   |             19.4 |
| JAL           | Jalal-Abad oblast |              118.9 |          31229 |          32.9 |             15.8 |
| BAT           | Batken oblast     |               84.5 |          26662 |          44   |             20   |
| OSO           | Osh oblast        |               75.8 |          25200 |          19.8 |             23.4 |


## q5_economy_structure

**Dominant GRP sector of each region in 2024 (largest share among the tracked sectors).**

```sql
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
```

| region            | top_sector   |   share_pct |
|:------------------|:-------------|------------:|
| Issyk-Kul oblast  | manuf        |        50.5 |
| Talas oblast      | manuf        |        38.9 |
| Osh city          | trade        |        24.2 |
| Osh oblast        | agri         |        23.4 |
| Chui oblast       | manuf        |        22.5 |
| Batken oblast     | agri         |        20   |
| Naryn oblast      | trade        |        19.4 |
| Jalal-Abad oblast | trade        |        18.4 |
| Bishkek city      | trade        |        17.8 |


## q6_poverty_and_remittances

**National poverty vs remittances (% of GDP, World Bank) - joins the two sources by year.**

```sql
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
```

|   year |   poverty_kgz |   remittances_pct_gdp |   inflation_pct |
|-------:|--------------:|----------------------:|----------------:|
|   2013 |          37   |                  31.1 |             6.6 |
|   2014 |          30.6 |                  30   |             7.5 |
|   2015 |          32.1 |                  25.3 |             6.5 |
|   2016 |          25.4 |                  29.3 |             0.4 |
|   2017 |          25.6 |                  32.3 |             3.2 |
|   2018 |          22.4 |                  32.5 |             1.5 |
|   2019 |          20.1 |                  28.8 |             1.1 |
|   2020 |          25.3 |                  31.8 |             6.3 |
|   2021 |          33.3 |                  32.6 |            11.9 |
|   2022 |          33.2 |                  26.9 |            13.9 |
|   2023 |          29.8 |                  18.9 |            10.8 |
|   2024 |          25.7 |                  17.6 |             5   |


## q7_real_wage_growth_avg

**Average real wage growth 2014-2024 per region (deflated by the regional CPI).**

```sql
-- Q: Average real wage growth 2014-2024 per region (deflated by the regional CPI).
SELECT region, ROUND(AVG(value), 2) AS avg_real_wage_growth_pct,
       ROUND(MIN(value), 1) AS worst_year_pct, ROUND(MAX(value), 1) AS best_year_pct
FROM v_regional_long
WHERE indicator = 'real_wage_growth' AND year BETWEEN 2014 AND 2024 AND region_type <> 'country'
GROUP BY region
ORDER BY avg_real_wage_growth_pct DESC;
```

| region            |   avg_real_wage_growth_pct |   worst_year_pct |   best_year_pct |
|:------------------|---------------------------:|-----------------:|----------------:|
| Talas oblast      |                       6.92 |             -9.4 |            35.9 |
| Osh oblast        |                       5.46 |            -10.9 |            43.9 |
| Bishkek city      |                       5.32 |             -8.9 |            16.1 |
| Batken oblast     |                       4.72 |            -11.6 |            38.3 |
| Osh city          |                       4.49 |             -9.8 |            32.4 |
| Chui oblast       |                       4.36 |            -11.9 |            20.9 |
| Jalal-Abad oblast |                       4.22 |            -13.2 |            24.2 |
| Naryn oblast      |                       4.19 |            -12.5 |            24   |
| Issyk-Kul oblast  |                       2.69 |             -2.9 |            13.9 |


## q8_data_coverage

**Data quality - how many region-year values does each indicator have in 2013-2024 (max 108)?**

```sql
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
```

| indicator               | source       |   n_values |   first_year |   last_year |   n_preliminary |
|:------------------------|:-------------|-----------:|-------------:|------------:|----------------:|
| electricity_access      | NSC_OPENDATA |         45 |         2018 |        2022 |               0 |
| fdi_inflow              | NSC_XLSX     |        106 |         2013 |        2024 |               0 |
| fdi_per_capita          | DERIVED      |        106 |         2013 |        2024 |               0 |
| real_wage_growth        | DERIVED      |        107 |         2013 |        2024 |               0 |
| avg_wage                | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| birth_rate              | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| cpi_regional            | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| crimes                  | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| crimes_per_10k          | DERIVED      |        108 |         2013 |        2024 |               0 |
| death_rate              | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_per_capita          | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_real_growth         | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_agri          | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_constr        | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_finance       | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_hospitality   | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_ict           | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_manuf         | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_mining        | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_public_admin  | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_trade         | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_share_transport     | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| grp_total               | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| hospitality_per_capita  | DERIVED      |        108 |         2013 |        2024 |               0 |
| hotels_restaurants      | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| housing_commissioned    | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| housing_m2_per_1000     | DERIVED      |        108 |         2013 |        2024 |               0 |
| income_ratio            | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| industrial_output       | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| industry_per_capita     | DERIVED      |        108 |         2013 |        2024 |               0 |
| investment_fixed        | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| investment_per_capita   | DERIVED      |        108 |         2013 |        2024 |               0 |
| natural_increase        | DERIVED      |        108 |         2013 |        2024 |               0 |
| new_jobs                | NSC_XLSX     |        108 |         2013 |        2024 |               9 |
| new_jobs_per_1000       | DERIVED      |        108 |         2013 |        2024 |               0 |
| population              | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| poverty_rate            | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| reg_unemployed_per_1000 | DERIVED      |        108 |         2013 |        2024 |               0 |
| registered_unemployed   | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| retail_per_capita       | DERIVED      |        108 |         2013 |        2024 |               0 |
| retail_turnover         | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| unemployment_rate       | NSC_XLSX     |        108 |         2013 |        2024 |               0 |
| wage_to_national        | DERIVED      |        108 |         2013 |        2024 |               0 |


## q9_provenance

**Which raw files does the database come from (source, file, checksum)?**

```sql
-- Q: Which raw files does the database come from (source, file, checksum)?
SELECT s.code AS source, rf.path, rf.bytes, SUBSTR(rf.sha256, 1, 12) AS sha256_12
FROM raw_file rf JOIN dim_source s ON s.source_id = rf.source_id
ORDER BY s.code, rf.path;
```

| source        | path                                |   bytes | sha256_12    |
|:--------------|:------------------------------------|--------:|:-------------|
| GEOBOUNDARIES | geo/kgz_adm1.geojson                |  177945 | 8bd3896ad962 |
| NSC_OPENDATA  | nsc_opendata/120.json               |    3288 | 0151486084d3 |
| NSC_OPENDATA  | nsc_opendata/28.json                |    3242 | 999fcb7c4beb |
| NSC_OPENDATA  | nsc_opendata/5766.json              |    3295 | 974feb3289a1 |
| NSC_XLSX      | nsc_xlsx/1115.xlsx                  |   15012 | 0aebfe5fe94d |
| NSC_XLSX      | nsc_xlsx/1151.xls                   |   66048 | fcf1f82b14c9 |
| NSC_XLSX      | nsc_xlsx/1156.xls                   |   49152 | 445aafd35a61 |
| NSC_XLSX      | nsc_xlsx/1228.xlsx                  |  120658 | 6273175cd7e6 |
| NSC_XLSX      | nsc_xlsx/1293.xlsx                  |   23546 | 8fb2f9a3914a |
| NSC_XLSX      | nsc_xlsx/1294.xls                   |   48128 | 640daf8c49f6 |
| NSC_XLSX      | nsc_xlsx/341.xlsx                   |   14055 | 301e7465784f |
| NSC_XLSX      | nsc_xlsx/378.xls                    |   76288 | 729596faf72b |
| NSC_XLSX      | nsc_xlsx/384.xls                    |   89600 | e3046bff7969 |
| NSC_XLSX      | nsc_xlsx/396.xls                    |   91136 | 3d9384788049 |
| NSC_XLSX      | nsc_xlsx/446.xlsx                   |   38735 | a850a59faaf9 |
| NSC_XLSX      | nsc_xlsx/451.xls                    |   71168 | d81eac1d57c3 |
| NSC_XLSX      | nsc_xlsx/457.xls                    |   37888 | 1e2d9f965204 |
| NSC_XLSX      | nsc_xlsx/729.xlsx                   |   15795 | 88a8c4be623d |
| NSC_XLSX      | nsc_xlsx/743.xlsx                   |   21088 | 90a8b415906d |
| NSC_XLSX      | nsc_xlsx/744.xlsx                   |   15008 | b90c329284d2 |
| NSC_XLSX      | nsc_xlsx/799.xlsx                   |   14572 | 776910e8f2f5 |
| NSC_XLSX      | nsc_xlsx/807.xlsx                   |   18508 | 0f906c2ac34e |
| NSC_XLSX      | nsc_xlsx/821.xls                    |   34304 | cd0042217c71 |
| NSC_XLSX      | nsc_xlsx/934.xlsx                   |   21544 | 3b9d40e5104f |
| WORLDBANK     | worldbank/BX.TRF.PWKR.DT.GD.ZS.json |    6451 | 58a00e95798d |
| WORLDBANK     | worldbank/FP.CPI.TOTL.ZG.json       |    6200 | b970ac77cbc6 |
| WORLDBANK     | worldbank/NY.GDP.MKTP.KD.ZG.json    |    5874 | 984422d163c1 |
| WORLDBANK     | worldbank/PA.NUS.FCRF.json          |    6506 | 738879c46ab8 |
