"""Step 2 - clean the raw files with pandas and build one tidy (long) table.

Output: data/processed/regional_long.csv   region x year x indicator
        data/processed/national_long.csv   year x indicator (World Bank)
        data/processed/cleaning_log.csv    every non-trivial cleaning decision
        data/processed/crosscheck_xlsx_vs_json.csv  Excel vs Open Data API check

Main problems in the raw NSC tables and how they are handled
  * 3-language header block (Kyrgyz / Russian / English) and notes rows
    -> find the row that contains "Items" / "Наименование показателей" and
       read the year columns from it
  * year cells such as "2025*", "2024 1", 2024.0 -> regex on the first 4 digits;
    "*" means preliminary and is kept as a flag
  * missing values written as "-", "…", "x" or empty -> NaN
  * districts and towns listed under every oblast (retail, hotels tables)
    -> only the exact oblast / city rows are matched (regex on the Russian label)
  * several tables (blocks) on one sheet -> only the first block is read
  * Osh city is part of Osh oblast before 2013; some tables write 0 there
    -> values of Osh city before 2013 are set to NaN (and logged)
"""
import json
import re

import numpy as np
import pandas as pd

from config import (GRP_SECTORS, NSC_GRP_SECTORS_ID, NSC_OPENDATA, NSC_REGIONAL,
                    PROCESSED, RAW, REGION_EN_PATTERNS, REGIONS, WORLDBANK)

log = []  # cleaning log rows


def note(step, detail, n=None):
    log.append({"step": step, "detail": detail, "rows_affected": n})


def norm(label):
    """lower-case label without any whitespace; used for region matching"""
    return re.sub(r"\s+", "", str(label)).lower()


def to_number(v):
    if isinstance(v, (int, float, np.number)):
        return float(v)
    s = str(v).strip().replace(",", ".").replace("\xa0", "")
    s = re.sub(r"[*)]+$", "", s)  # footnote marks after a number
    try:
        return float(s)
    except ValueError:
        return np.nan  # "-", "…", "x", ""


def raw_file(table_id):
    files = sorted((RAW / "nsc_xlsx").glob(f"{table_id}.xls*"))
    if not files:
        raise FileNotFoundError(f"table {table_id} missing - run 01_collect.py first")
    return files[0]


def header_rows(df):
    """indices of rows that start a table block (contain the 'Items' header)"""
    out = []
    for i in range(len(df)):
        cells = " ".join(str(v) for v in df.iloc[i, :3].tolist())
        if "Items" in cells or "Наименование показател" in cells:
            out.append(i)
    return out


def year_columns(df, hdr):
    cols = {}
    for c in range(3, df.shape[1]):
        v = df.iat[hdr, c]
        if isinstance(v, (int, float, np.number)) and not pd.isna(v):
            s = str(int(v))
        else:
            s = str(v)
        m = re.match(r"^\s*(\d{4})(.*)$", s)
        if m and 1990 <= int(m.group(1)) <= 2030:
            cols[c] = (int(m.group(1)), "*" in m.group(2))
    return cols


def parse_regional_table(table_id, key):
    """first block of an NSC regional table -> long rows"""
    df = pd.read_excel(raw_file(table_id), header=None, sheet_name=0)
    hdrs = header_rows(df)
    if not hdrs:
        raise ValueError(f"{table_id}: header row not found")
    start = hdrs[0]
    end = hdrs[1] if len(hdrs) > 1 else len(df)
    ycols = year_columns(df, start)
    rows, found = [], set()
    for i in range(start + 1, end):
        label = norm(df.iat[i, 1])
        for code, _en, _ru, _t, pattern in REGIONS:
            if code in found or not re.match(pattern, label):
                continue
            found.add(code)
            for c, (year, prelim) in ycols.items():
                rows.append({"region_code": code, "year": year, "indicator": key,
                             "value": to_number(df.iat[i, c]), "is_preliminary": prelim,
                             "source": "NSC_XLSX", "source_ref": str(table_id)})
    missing = {r[0] for r in REGIONS} - found
    if missing:
        note("parse", f"{key} (table {table_id}): regions not found {sorted(missing)}")
    return rows


def parse_grp_sectors():
    """table 1228: one sheet per region, block 1 = GRP by activity (mln som),
    block 3 = real growth rate of GRP (% to previous year)"""
    sheets = pd.read_excel(raw_file(NSC_GRP_SECTORS_ID), header=None, sheet_name=None)
    rows = []
    for name, df in sheets.items():
        top = [norm(v) for v in df.iloc[:4, 1].tolist()]
        code = next((c for c, _e, _r, _t, p in REGIONS for lab in top if re.match(p, lab)), None)
        if code is None:
            continue  # e.g. the empty sheet "Лист1"
        hdrs = header_rows(df)
        blocks = [(h, hdrs[k + 1] if k + 1 < len(hdrs) else len(df)) for k, h in enumerate(hdrs)]
        ycols = year_columns(df, blocks[0][0])
        values = {}
        for i in range(blocks[0][0] + 1, blocks[0][1]):
            en = str(df.iat[i, 2]).strip()
            if en.startswith("Gross regional product"):
                values["total"] = i
            for prefix, k in GRP_SECTORS.items():
                if en.startswith(prefix) and k not in values:
                    values[k] = i
        for c, (year, prelim) in ycols.items():
            total = to_number(df.iat[values["total"], c])
            for k in GRP_SECTORS.values():
                if k in values and total and not np.isnan(total):
                    share = to_number(df.iat[values[k], c]) / total * 100
                    rows.append({"region_code": code, "year": year, "indicator": f"grp_share_{k}",
                                 "value": share, "is_preliminary": prelim,
                                 "source": "NSC_XLSX", "source_ref": f"{NSC_GRP_SECTORS_ID}:{name}"})
        if len(blocks) >= 3:  # real growth block
            h, e = blocks[2]
            yc = year_columns(df, h)
            for i in range(h + 1, e):
                if str(df.iat[i, 2]).strip().startswith("Gross regional product"):
                    for c, (year, prelim) in yc.items():
                        rows.append({"region_code": code, "year": year, "indicator": "grp_real_growth",
                                     "value": to_number(df.iat[i, c]), "is_preliminary": prelim,
                                     "source": "NSC_XLSX", "source_ref": f"{NSC_GRP_SECTORS_ID}:{name}"})
                    break
    note("parse", f"GRP sector shares computed as sector / total GRP * 100 for {len(GRP_SECTORS)} sectors")
    return rows


def parse_opendata():
    rows = []
    for key, (cat, *_r) in NSC_OPENDATA.items():
        d = json.loads((RAW / "nsc_opendata" / f"{cat}.json").read_text(encoding="utf-8"))
        for rec in d["data"]:
            title = rec["title_en"].lower()
            code = next((c for c, p in REGION_EN_PATTERNS.items() if re.search(p, title)), None)
            if code is None:
                note("parse", f"opendata {cat}: unmatched label {rec['title_en']!r}")
                continue
            for v in rec["values"]:
                rows.append({"region_code": code, "year": int(v["key"]), "indicator": key,
                             "value": to_number(v["value"]), "is_preliminary": False,
                             "source": "NSC_OPENDATA", "source_ref": str(cat)})
    return rows


def parse_worldbank():
    rows = []
    for key, (code, *_r) in WORLDBANK.items():
        d = json.loads((RAW / "worldbank" / f"{code}.json").read_text(encoding="utf-8"))
        for rec in d[1]:
            if rec["value"] is not None:
                rows.append({"year": int(rec["date"]), "indicator": key, "value": float(rec["value"]),
                             "source": "WORLDBANK", "source_ref": code})
    return pd.DataFrame(rows)


def add_derived(df):
    """per-capita and ratio indicators; formulas are stored in the DB too"""
    w = df.pivot_table(index=["region_code", "year"], columns="indicator", values="value")
    pop = w["population"]  # thousand people, start of year
    nat = w.xs("KGZ", level="region_code")
    d = pd.DataFrame(index=w.index)
    d["investment_per_capita"] = w["investment_fixed"] / pop            # thous som / person
    d["retail_per_capita"] = w["retail_turnover"] / pop                 # thous som / person
    d["industry_per_capita"] = w["industrial_output"] / pop             # thous som / person
    d["hospitality_per_capita"] = w["hotels_restaurants"] / pop * 1000  # som / person
    d["fdi_per_capita"] = w["fdi_inflow"] / pop                         # USD / person
    d["housing_m2_per_1000"] = w["housing_commissioned"] * 1000 / pop   # m2 per 1000 people
    d["crimes_per_10k"] = w["crimes"] / pop * 10                        # per 10 000 people
    d["new_jobs_per_1000"] = w["new_jobs"] / pop                        # per 1000 people
    d["reg_unemployed_per_1000"] = w["registered_unemployed"] / pop     # per 1000 people
    d["natural_increase"] = w["birth_rate"] - w["death_rate"]           # per 1000
    years = w.index.get_level_values("year")
    d["wage_to_national"] = w["avg_wage"].values / nat["avg_wage"].reindex(years).values * 100
    # real wage growth: nominal growth deflated by the regional CPI (prev. year = 100)
    wage_prev = w["avg_wage"].groupby(level="region_code").shift(1)
    d["real_wage_growth"] = (w["avg_wage"] / wage_prev) / (w["cpi_regional"] / 100) * 100 - 100
    out = d.reset_index().melt(id_vars=["region_code", "year"], var_name="indicator", value_name="value")
    out = out.dropna(subset=["value"])
    out["is_preliminary"] = False
    out["source"] = "DERIVED"
    out["source_ref"] = "02_clean.add_derived"
    note("derive", f"{out['indicator'].nunique()} derived indicators (per capita, ratios, real wage growth)", len(out))
    return out


def main():
    rows = []
    for key, (tid, *_r) in NSC_REGIONAL.items():
        rows += parse_regional_table(tid, key)
    rows += parse_grp_sectors()
    xl = pd.DataFrame(rows)
    note("parse", f"NSC Excel: {xl['indicator'].nunique()} indicators, {len(xl)} raw values")

    # Osh city did not exist as a separate unit before 2013
    bad = (xl.region_code == "OSC") & (xl.year < 2013)
    note("clean", "Osh city values before 2013 set to NaN (city was part of Osh oblast; tables show 0 or '-')", int(bad.sum()))
    xl.loc[bad, "value"] = np.nan

    n_nan = int(xl["value"].isna().sum())
    xl = xl.dropna(subset=["value"])
    note("clean", "dropped empty cells ('-', '…', blank)", n_nan)

    dup = xl.duplicated(["region_code", "year", "indicator"]).sum()
    assert dup == 0, f"{dup} duplicated keys"

    od = pd.DataFrame(parse_opendata()).dropna(subset=["value"])

    # cross-check Excel vs Open Data API (same publisher, different format)
    chk = []
    for js, xk in [("poverty_rate_json", "poverty_rate"), ("grp_per_capita_json", "grp_per_capita")]:
        a = od[od.indicator == js][["region_code", "year", "value"]]
        b = xl[xl.indicator == xk][["region_code", "year", "value"]]
        m = a.merge(b, on=["region_code", "year"], suffixes=("_json", "_xlsx"))
        m["indicator"] = xk
        m["abs_diff"] = (m.value_json - m.value_xlsx).abs()
        chk.append(m)
    chk = pd.concat(chk)
    chk.to_csv(PROCESSED / "crosscheck_xlsx_vs_json.csv", index=False)
    note("validate", f"Excel vs JSON: {len(chk)} pairs, max abs diff {chk.abs_diff.max():.3f}, "
                     f"pairs with diff > 0.1: {(chk.abs_diff > 0.1).sum()}", len(chk))
    # only the indicator that exists solely in the API is kept from it
    od = od[od.indicator == "electricity_access"]

    derived = add_derived(xl)
    long = pd.concat([xl, od, derived], ignore_index=True)
    long["year"] = long["year"].astype(int)
    long = long.sort_values(["indicator", "region_code", "year"]).reset_index(drop=True)
    long.to_csv(PROCESSED / "regional_long.csv", index=False)

    nat = parse_worldbank()
    nat.to_csv(PROCESSED / "national_long.csv", index=False)

    # simple range checks (log only, values are not changed)
    for ind in ["poverty_rate", "unemployment_rate", "electricity_access"]:
        s = long[long.indicator == ind]["value"]
        note("validate", f"{ind}: min {s.min():.2f}, max {s.max():.2f} (expected 0-100)")
    neg = long[(long.value < 0) & ~long.indicator.isin(["natural_increase", "real_wage_growth"])]
    note("validate", f"negative values outside growth indicators: {len(neg)}", len(neg))

    pd.DataFrame(log).to_csv(PROCESSED / "cleaning_log.csv", index=False)
    print(f"regional_long: {len(long):,} rows, {long.indicator.nunique()} indicators, "
          f"years {long.year.min()}-{long.year.max()}")
    print(f"national_long: {len(nat):,} rows")
    print(pd.DataFrame(log).to_string())


if __name__ == "__main__":
    main()
