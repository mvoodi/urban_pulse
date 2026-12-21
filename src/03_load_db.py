"""Step 3 - create the SQLite database from sql/schema.sql and load the clean data.

Why SQLite: the data is small (~10k facts), the project must run on any laptop
without a server, and one file is easy to submit and to open in DB Browser.
The schema keeps values together with their metadata (unit, source, formula),
and SQLite supports the SQL we need (joins, views, window functions).

Also draws the schema picture reports/figures/db_schema.png.
"""
import sqlite3

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from config import (DB_PATH, FIG, NSC_OPENDATA, NSC_REGIONAL, PROCESSED, RAW, REGIONS,
                    SOURCES, SQL_DIR, WORLDBANK, GEO_ISO_TO_CODE, NSC_GRP_SECTORS_ID, GRP_SECTORS)

DERIVED = {  # code: (english name, unit, formula)
    "investment_per_capita": ("Investment in fixed capital per capita", "thous. som/person", "investment_fixed / population"),
    "retail_per_capita": ("Retail turnover per capita", "thous. som/person", "retail_turnover / population"),
    "industry_per_capita": ("Industrial output per capita", "thous. som/person", "industrial_output / population"),
    "hospitality_per_capita": ("Hotel & restaurant services per capita", "som/person", "hotels_restaurants / population * 1000"),
    "fdi_per_capita": ("FDI inflow per capita", "USD/person", "fdi_inflow / population"),
    "housing_m2_per_1000": ("Housing commissioned per 1000 people", "m2", "housing_commissioned * 1000 / population"),
    "crimes_per_10k": ("Registered crimes per 10 000 people", "cases", "crimes / population * 10"),
    "new_jobs_per_1000": ("New jobs per 1000 people", "jobs", "new_jobs / population"),
    "reg_unemployed_per_1000": ("Registered unemployed per 1000 people", "persons", "registered_unemployed / population"),
    "natural_increase": ("Natural increase", "per 1000", "birth_rate - death_rate"),
    "wage_to_national": ("Average wage relative to national", "%", "avg_wage / avg_wage(KGZ) * 100"),
    "real_wage_growth": ("Real wage growth", "%", "(avg_wage / avg_wage[t-1]) / (cpi_regional / 100) * 100 - 100"),
}
SECTOR_NAMES = {v: k for k, v in GRP_SECTORS.items()}


def build_dimensions():
    src = pd.DataFrame([{"code": k, "name": v["name"], "url_template": v["url"],
                         "format": v["format"], "license": v["license"]} for k, v in SOURCES.items()]
                       + [{"code": "DERIVED", "name": "Computed in src/02_clean.py from NSC indicators",
                           "url_template": None, "format": "computed", "license": None}])
    src.insert(0, "source_id", range(1, len(src) + 1))
    sid = dict(zip(src.code, src.source_id))

    iso = {v: k for k, v in GEO_ISO_TO_CODE.items()}
    reg = pd.DataFrame([{"code": c, "name_en": en, "name_ru": ru, "region_type": t, "iso_3166_2": iso.get(c)}
                        for c, en, ru, t, _p in REGIONS])
    reg.insert(0, "region_id", range(1, len(reg) + 1))

    ind = []
    for k, (tid, en, ru, unit, cat) in NSC_REGIONAL.items():
        ind.append(dict(code=k, name_en=en, name_ru=ru, unit=unit, category=cat, level="regional",
                        source_id=sid["NSC_XLSX"], source_table=str(tid), formula=None))
    for short, prefix in SECTOR_NAMES.items():
        ind.append(dict(code=f"grp_share_{short}", name_en=f"GRP share: {prefix}", name_ru=None, unit="% of GRP",
                        category="economy", level="regional", source_id=sid["NSC_XLSX"],
                        source_table=str(NSC_GRP_SECTORS_ID), formula="sector GRP / total GRP * 100"))
    ind.append(dict(code="grp_real_growth", name_en="Real GRP growth (previous year = 100)", name_ru=None, unit="%",
                    category="economy", level="regional", source_id=sid["NSC_XLSX"],
                    source_table=str(NSC_GRP_SECTORS_ID), formula=None))
    for k, (cat, en, ru, unit) in NSC_OPENDATA.items():
        if k == "electricity_access":
            ind.append(dict(code=k, name_en=en, name_ru=ru, unit=unit, category="infrastructure", level="regional",
                            source_id=sid["NSC_OPENDATA"], source_table=str(cat), formula=None))
    for k, (en, unit, formula) in DERIVED.items():
        ind.append(dict(code=k, name_en=en, name_ru=None, unit=unit, category="derived", level="regional",
                        source_id=sid["DERIVED"], source_table=None, formula=formula))
    for k, (code, en, unit) in WORLDBANK.items():
        ind.append(dict(code=k, name_en=en, name_ru=None, unit=unit, category="national context", level="national",
                        source_id=sid["WORLDBANK"], source_table=code, formula=None))
    ind = pd.DataFrame(ind)
    ind.insert(0, "indicator_id", range(1, len(ind) + 1))
    return src, reg, ind


def draw_schema(path):
    tables = {
        "dim_source": ["source_id PK", "code UQ", "name", "url_template", "format", "license"],
        "dim_region": ["region_id PK", "code UQ", "name_en", "name_ru", "region_type", "iso_3166_2"],
        "dim_indicator": ["indicator_id PK", "code UQ", "name_en / name_ru", "unit", "category", "level",
                          "source_id FK", "source_table", "formula"],
        "fact_regional": ["region_id PK,FK", "year PK", "indicator_id PK,FK", "value", "is_preliminary"],
        "fact_national": ["year PK", "indicator_id PK,FK", "value"],
        "raw_file": ["file_id PK", "source_id FK", "url", "path", "bytes", "sha256", "downloaded_utc"],
    }
    pos = {"dim_region": (0.3, 8.6), "fact_regional": (4.3, 8.6), "dim_indicator": (8.3, 9.2),
           "fact_national": (8.3, 3.6), "dim_source": (12.3, 8.6), "raw_file": (12.3, 4.4)}
    fig, ax = plt.subplots(figsize=(16, 9))
    ax.set_xlim(0, 16); ax.set_ylim(0.2, 9.4); ax.axis("off")
    w, lh = 3.2, 0.42
    anchors = {}
    for t, cols in tables.items():
        x, ytop = pos[t]
        h = lh * (len(cols) + 1)
        fact = t.startswith("fact")
        ax.add_patch(FancyBboxPatch((x, ytop - h), w, h, boxstyle="round,pad=0.02",
                                    fc="#fdf3e7" if fact else "#eef3fb", ec="#333", lw=1.2))
        ax.add_patch(FancyBboxPatch((x, ytop - lh), w, lh, boxstyle="round,pad=0.02",
                                    fc="#e8a25a" if fact else "#4a78b5", ec="#333", lw=1.2))
        ax.text(x + w / 2, ytop - lh / 2, t, ha="center", va="center", color="white", weight="bold", fontsize=11)
        for k, c in enumerate(cols):
            ax.text(x + 0.12, ytop - lh * (k + 1.5), c, va="center", fontsize=9.5,
                    weight="bold" if "PK" in c else "normal")
        anchors[t] = (x, ytop - h, x + w, ytop)  # x0, y0, x1, y1

    def arrow(a, b, label):
        ax0, ay0, ax1, ay1 = anchors[a]
        bx0, by0, bx1, by1 = anchors[b]
        if abs(ax0 - bx0) < 0.1:  # same column: vertical arrow from top of a to bottom of b
            xa = xb = ax0 + w / 2
            ya, yb = ay1, by0
        else:
            xa, xb = (ax1, bx0) if ax0 < bx0 else (ax0, bx1)
            ya = yb = min(ay1, by1) - 1.2
        ax.annotate("", xy=(xb, yb), xytext=(xa, ya), arrowprops=dict(arrowstyle="-|>", color="#555", lw=1.4))
        ax.text((xa + xb) / 2 + (0.1 if xa == xb else 0), (ya + yb) / 2 + 0.12, label,
                fontsize=8.5, color="#555", ha="left" if xa == xb else "center")
    arrow("fact_regional", "dim_region", "region_id")
    arrow("fact_regional", "dim_indicator", "indicator_id")
    arrow("fact_national", "dim_indicator", "indicator_id")
    arrow("dim_indicator", "dim_source", "source_id")
    arrow("raw_file", "dim_source", "source_id")
    ax.text(0.3, 3.0, "UrbanPulse KG - SQLite star schema\nFacts (orange) are long: one row per region / year / indicator.\n"
            "Views: v_regional_long (joined, readable), v_panel_core (wide panel for the app).",
            fontsize=10, va="top")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    long = pd.read_csv(PROCESSED / "regional_long.csv")
    nat = pd.read_csv(PROCESSED / "national_long.csv")
    manifest = pd.read_csv(RAW / "manifest.csv")
    src, reg, ind = build_dimensions()

    missing = set(long.indicator) - set(ind.code)
    assert not missing, f"indicators without metadata: {missing}"

    rid = dict(zip(reg.code, reg.region_id))
    iid = dict(zip(ind.code, ind.indicator_id))
    sid = dict(zip(src.code, src.source_id))
    fr = pd.DataFrame({"region_id": long.region_code.map(rid), "year": long.year,
                       "indicator_id": long.indicator.map(iid), "value": long.value,
                       "is_preliminary": long.is_preliminary.astype(int)})
    fn = pd.DataFrame({"year": nat.year, "indicator_id": nat.indicator.map(iid), "value": nat.value})
    rf = pd.DataFrame({"source_id": manifest.source.map(sid), "url": manifest.url, "path": manifest.file,
                       "bytes": manifest.bytes, "sha256": manifest.sha256,
                       "downloaded_utc": manifest.downloaded_utc})

    if DB_PATH.exists():
        DB_PATH.unlink()
    con = sqlite3.connect(DB_PATH)
    con.executescript((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    for name, df in [("dim_source", src), ("dim_region", reg), ("dim_indicator", ind),
                     ("fact_regional", fr), ("fact_national", fn), ("raw_file", rf)]:
        df.to_sql(name, con, if_exists="append", index=False)
    con.commit()

    # integrity checks
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    assert not fk, f"foreign key violations: {fk[:5]}"
    for t in ["dim_source", "dim_region", "dim_indicator", "fact_regional", "fact_national", "raw_file"]:
        print(f"{t:15s} {con.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>6} rows")
    con.close()

    draw_schema(FIG / "db_schema.png")
    print(f"database: {DB_PATH}\nschema picture: {FIG / 'db_schema.png'}")


if __name__ == "__main__":
    main()
