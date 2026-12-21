"""Read the analysis panel from the SQLite database (used by EDA, models and the app)."""
import sqlite3

import pandas as pd

from config import DB_PATH, YEAR_MAX, YEAR_MIN

REGION_ORDER = ["BIS", "OSC", "CHU", "ISS", "TAL", "OSO", "JAL", "NAR", "BAT"]


def read_sql(query, params=None):
    with sqlite3.connect(DB_PATH) as con:
        return pd.read_sql_query(query, con, params=params)


def load_panel(year_min=YEAR_MIN, year_max=YEAR_MAX, include_country=False):
    """wide panel: one row per (region_code, year), one column per indicator"""
    long = read_sql(
        "SELECT region_code, region, region_type, year, indicator, value "
        "FROM v_regional_long WHERE year BETWEEN ? AND ?", (year_min, year_max))
    if not include_country:
        long = long[long.region_type != "country"]
    wide = long.pivot_table(index=["region_code", "region", "region_type", "year"],
                            columns="indicator", values="value").reset_index()
    wide.columns.name = None
    return wide.sort_values(["region_code", "year"]).reset_index(drop=True)


def load_national(year_min=YEAR_MIN, year_max=YEAR_MAX):
    nat = read_sql(
        "SELECT n.year, i.code AS indicator, n.value FROM fact_national n "
        "JOIN dim_indicator i ON i.indicator_id = n.indicator_id WHERE n.year BETWEEN ? AND ?",
        (year_min, year_max))
    return nat.pivot_table(index="year", columns="indicator", values="value").reset_index()


def indicator_meta():
    return read_sql("SELECT i.code, i.name_en, i.unit, i.category, i.formula, s.code AS source, i.source_table "
                    "FROM dim_indicator i JOIN dim_source s ON s.source_id = i.source_id")
