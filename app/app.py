"""UrbanPulse KG - Regional Development Intelligence dashboard.

Run from the project root:   streamlit run app/app.py
Requires the pipeline outputs (python run_all.py).
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from config import CITY_POINTS, DB_PATH, PROCESSED, RAW, REPORTS_DIR, YEAR_MAX, YEAR_MIN  # noqa: E402

st.set_page_config(page_title="UrbanPulse KG", page_icon="📊", layout="wide")

if not DB_PATH.exists():
    st.error("Database not found. Run `python run_all.py` from the project root first.")
    st.stop()


# ------------------------------------------------------------------ data access
@st.cache_data
def q(sql, params=()):
    with sqlite3.connect(DB_PATH) as con:
        return pd.read_sql_query(sql, con, params=params)


@st.cache_data
def long_df():
    # analysis window only: Osh city is not reported separately before 2013, 2025+ is preliminary
    return q("SELECT region_code, region, region_type, year, indicator, indicator_name, unit, value, source "
             "FROM v_regional_long WHERE year BETWEEN ? AND ?", (YEAR_MIN, YEAR_MAX))


@st.cache_data
def meta():
    return q("SELECT i.code, i.name_en, i.name_ru, i.unit, i.category, i.formula, s.code AS source, "
             "i.source_table FROM dim_indicator i JOIN dim_source s ON s.source_id = i.source_id "
             "WHERE i.level = 'regional' ORDER BY i.category, i.code")


def _signed_area(ring):
    return sum(x0 * y1 - x1 * y0 for (x0, y0, *_a), (x1, y1, *_b) in zip(ring, ring[1:])) / 2


def _rewind(poly):
    """plotly geo (d3) wants exterior rings clockwise, GeoJSON RFC 7946 gives counter-clockwise"""
    out = []
    for i, ring in enumerate(poly):
        clockwise = _signed_area(ring) < 0
        want_cw = i == 0
        out.append(ring if clockwise == want_cw else ring[::-1])
    return out


@st.cache_data
def geojson():
    g = json.loads((RAW / "geo" / "kgz_adm1.geojson").read_text(encoding="utf-8"))
    for f in g["features"]:
        geom = f["geometry"]
        if geom["type"] == "Polygon":
            geom["coordinates"] = _rewind(geom["coordinates"])
        elif geom["type"] == "MultiPolygon":
            geom["coordinates"] = [_rewind(p) for p in geom["coordinates"]]
    return g


@st.cache_data
def read_csv(path):
    return pd.read_csv(path)


L = long_df()
M = meta()
LABEL = {r.code: f"{r.name_en} ({r.unit})" for r in M.itertuples()}
REG = L[L.region_type != "country"]
REGIONS = REG[["region_code", "region"]].drop_duplicates().sort_values("region")
YEARS = sorted(REG.year.unique())
DEFAULT_YEAR = 2024 if 2024 in YEARS else YEARS[-1]


def series(ind, codes=None):
    d = L[L.indicator == ind]
    return d if codes is None else d[d.region_code.isin(codes)]


# ------------------------------------------------------------------ layout
st.title("UrbanPulse KG: Regional Development Intelligence")
st.caption("9 regions of Kyrgyzstan (7 oblasts + Bishkek + Osh city), 2013-2024. "
           "Sources: National Statistical Committee of the KR (Excel series + Open Data API), "
           "World Bank API, geoBoundaries. All numbers come from the downloaded official files.")

tabs = st.tabs(["Overview & map", "Region profile", "Compare", "Development clusters",
                "Poverty forecast", "Data, SQL & quality"])

# ------------------------------------------------------------------ 1. overview
with tabs[0]:
    c1, c2 = st.columns([1, 3])
    with c1:
        year = st.selectbox("Year", YEARS[::-1], index=YEARS[::-1].index(DEFAULT_YEAR))
        main_inds = ["poverty_rate", "grp_per_capita", "avg_wage", "unemployment_rate", "income_ratio",
                     "investment_per_capita", "retail_per_capita", "real_wage_growth", "grp_share_agri",
                     "birth_rate", "crimes_per_10k", "population"]
        ind = st.selectbox("Indicator", main_inds, format_func=lambda c: LABEL.get(c, c))
    nat = L[(L.region_code == "KGZ") & (L.year == year)].set_index("indicator").value
    k = st.columns(4)
    for col, (code, fmt) in zip(k, [("poverty_rate", "{:.1f} %"), ("avg_wage", "{:,.0f} som"),
                                    ("grp_per_capita", "{:,.1f} th. som"), ("unemployment_rate", "{:.1f} %")]):
        prev = L[(L.region_code == "KGZ") & (L.year == year - 1) & (L.indicator == code)].value
        val = nat.get(code)
        delta = None if prev.empty or val is None else f"{val - prev.iloc[0]:+.1f} vs {year - 1}"
        col.metric(f"Kyrgyz Republic: {LABEL[code].split(' (')[0]}",
                   fmt.format(val) if val is not None else "n/a", delta, delta_color="inverse"
                   if code in ("poverty_rate", "unemployment_rate") else "normal")

    d = series(ind)
    d = d[(d.year == year) & (d.region_type != "country")]
    with c2:
        if d.empty:
            st.info("No data for this indicator in the selected year.")
        else:
            iso = q("SELECT code, iso_3166_2 FROM dim_region")
            dm = d.merge(iso, left_on="region_code", right_on="code")
            fig = px.choropleth(dm[dm.iso_3166_2.notna()], geojson=geojson(), locations="iso_3166_2",
                                featureidkey="properties.shapeISO", color="value", hover_name="region",
                                color_continuous_scale="Reds" if ind in ("poverty_rate", "unemployment_rate",
                                                                         "crimes_per_10k") else "Blues",
                                labels={"value": LABEL[ind]})
            cities = dm[dm.region_code.isin(CITY_POINTS)]
            fig.add_trace(go.Scattergeo(lat=[CITY_POINTS[c][0] for c in cities.region_code],
                                        lon=[CITY_POINTS[c][1] for c in cities.region_code],
                                        text=[f"{r}: {v:,.1f}" for r, v in zip(cities.region, cities.value)],
                                        mode="markers+text", textposition="top center",
                                        marker=dict(size=14, color="black", symbol="star"), name="cities",
                                        hoverinfo="text"))
            fig.update_geos(fitbounds="locations", visible=False)
            fig.update_layout(height=430, margin=dict(l=0, r=0, t=30, b=0),
                              title=f"{LABEL[ind]}, {year} (cities shown as stars)")
            st.plotly_chart(fig, use_container_width=True)
    if not d.empty:
        bar = px.bar(d.sort_values("value"), x="value", y="region", orientation="h", text_auto=".1f",
                     labels={"value": LABEL[ind], "region": ""}, title=f"Ranking, {year}")
        kg = nat.get(ind)
        if kg is not None:
            bar.add_vline(x=kg, line_dash="dash", annotation_text=f"KR: {kg:,.1f}")
        st.plotly_chart(bar, use_container_width=True)

# ------------------------------------------------------------------ 2. region profile
with tabs[1]:
    rc = st.selectbox("Region", REGIONS.region_code, format_func=lambda c: REGIONS.set_index("region_code").region[c])
    rname = REGIONS.set_index("region_code").region[rc]
    inds = st.multiselect("Indicators (compared with the national value)",
                          ["poverty_rate", "unemployment_rate", "wage_to_national", "income_ratio",
                           "grp_real_growth", "real_wage_growth", "grp_per_capita", "avg_wage"],
                          default=["poverty_rate", "unemployment_rate", "wage_to_national"],
                          format_func=lambda c: LABEL.get(c, c))
    cols = st.columns(2)
    for i, ind_ in enumerate(inds):
        d = series(ind_, [rc, "KGZ"])
        fig = px.line(d, x="year", y="value", color="region", markers=True, title=LABEL[ind_],
                      labels={"value": "", "year": ""})
        cols[i % 2].plotly_chart(fig, use_container_width=True)
    sh = L[(L.region_code == rc) & L.indicator.str.startswith("grp_share_")].copy()
    sh["sector"] = sh.indicator.str.replace("grp_share_", "")
    fig = px.area(sh, x="year", y="value", color="sector", title=f"{rname}: structure of GRP, % (tracked sectors)",
                  labels={"value": "% of GRP", "year": ""})
    st.plotly_chart(fig, use_container_width=True)
    cl = read_csv(PROCESSED / "clusters.csv")
    path = cl[cl.region_code == rc].sort_values("year")
    runs = path.groupby((path.detail_cluster != path.detail_cluster.shift()).cumsum())
    st.markdown("**Development cluster path:** " + " → ".join(
        f"{g.detail_cluster.iloc[0]} ({g.year.min()}–{g.year.max()})" for _, g in runs))

# ------------------------------------------------------------------ 3. compare
with tabs[2]:
    c1, c2, c3 = st.columns(3)
    num = [c for c in M.code if c in set(REG.indicator)]
    xi = c1.selectbox("X axis", num, index=num.index("grp_per_capita"), format_func=lambda c: LABEL.get(c, c))
    yi = c2.selectbox("Y axis", num, index=num.index("poverty_rate"), format_func=lambda c: LABEL.get(c, c))
    yr = c3.select_slider("Years", YEARS, value=(YEARS[0], YEARS[-1]))
    w = REG[REG.indicator.isin([xi, yi]) & REG.year.between(*yr)].pivot_table(
        index=["region", "year"], columns="indicator", values="value").reset_index().dropna()
    if xi != yi and not w.empty:
        fig = px.scatter(w, x=xi, y=yi, color="region", hover_data=["year"], labels=LABEL,
                         log_x=xi in ("grp_per_capita", "investment_per_capita", "retail_per_capita"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Spearman correlation over the selected region-years: "
                   f"{w[xi].corr(w[yi], method='spearman'):.2f} (n = {len(w)}). Correlation is not causation; "
                   "regions differ in many ways at once.")
    ind_c = st.selectbox("Indicator over time", num, index=num.index("avg_wage"), format_func=lambda c: LABEL.get(c, c))
    sel = st.multiselect("Regions", REGIONS.region_code.tolist(), default=["BIS", "BAT", "ISS", "OSO"],
                         format_func=lambda c: REGIONS.set_index("region_code").region[c])
    fig = px.line(series(ind_c, sel + ["KGZ"]), x="year", y="value", color="region", markers=True,
                  labels={"value": LABEL[ind_c], "year": ""})
    st.plotly_chart(fig, use_container_width=True)

# ------------------------------------------------------------------ 4. clusters
with tabs[3]:
    cs = json.loads((REPORTS_DIR / "cluster_summary.json").read_text(encoding="utf-8"))
    cl = read_csv(PROCESSED / "clusters.csv")
    st.markdown(
        "Each **region-year** is described by 11 scale-free features (GRP per capita, wage, retail and "
        "investment per capita relative to the national value; poverty, unemployment, income ratio; "
        "shares of agriculture, manufacturing and trade in GRP; birth rate). "
        f"Stage 1: K-Means with k = {cs['k']} (best silhouette for k ≥ 3). "
        "Stage 2: the large agrarian cluster is clustered again (k = 3) to show sub-types.")
    ev = pd.DataFrame(cs["evaluation"] + cs["stage2"]["evaluation"])
    st.dataframe(ev, hide_index=True, use_container_width=True)
    st.caption("Baseline = grouping region-years by GRP per capita only. Higher silhouette / Calinski-Harabasz and "
               f"lower Davies-Bouldin are better. Bootstrap stability (ARI) of K-Means: "
               f"{cs['kmeans_bootstrap_ari_mean']:.2f} ± {cs['kmeans_bootstrap_ari_std']:.2f}.")
    st.image(str(ROOT / "reports" / "figures" / "cl_03_trajectories.png"),
             caption="Cluster of each region by year (numbers = cluster id, see legend)")
    for f in ["cluster_profiles.csv", "cluster_stage2_profiles.csv"]:
        st.dataframe(read_csv(REPORTS_DIR / f), hide_index=True, use_container_width=True)
    st.image(str(ROOT / "reports" / "figures" / "cl_04_pca.png"), caption="PCA map of region-years")

# ------------------------------------------------------------------ 5. forecast
with tabs[4]:
    fs = json.loads((REPORTS_DIR / "forecast_summary.json").read_text(encoding="utf-8"))
    fc = read_csv(PROCESSED / "forecast_2025.csv")
    wf = read_csv(PROCESSED / "forecast_walkforward.csv")
    reg = pd.DataFrame(fs["regression"])
    pers = reg[reg.model == "Persistence"].MAE.iloc[0]
    best = fs["best_model"]
    best_mae = reg[reg.model == best].MAE.iloc[0]
    st.markdown(
        f"**Task:** predict a region's poverty rate next year from data of the current year. "
        f"Walk-forward test on {fs['test_years'][0]}-{fs['test_years'][-1]} (54 region-years), "
        f"configurations chosen on validation years {fs['validation_years']}.")
    if best_mae >= pers:
        st.warning(f"Honest result: the best model ({best}, MAE {best_mae:.2f} p.p.) did **not** beat the "
                   f"naive baseline 'next year = this year' (MAE {pers:.2f} p.p.) on the test years. "
                   "Regional poverty comes from a household survey and jumps with shocks (2020-2021) that "
                   "yearly indicators do not foresee. Use the forecast below as a scenario, not as a fact.")
    st.dataframe(reg, hide_index=True, use_container_width=True)
    fig = go.Figure()
    fig.add_trace(go.Bar(x=fc.region, y=fc.poverty_rate, name=f"actual {int(fc.year.iloc[0])}", marker_color="#999"))
    fig.add_trace(go.Bar(x=fc.region, y=fc.forecast_model, name=f"{best} forecast {int(fc.forecast_year.iloc[0])}",
                         marker_color="#d62728",
                         error_y=dict(type="data", symmetric=False,
                                      array=fc.interval80_high - fc.forecast_model,
                                      arrayminus=fc.forecast_model - fc.interval80_low)))
    fig.update_layout(barmode="group", title="Poverty rate: latest actual vs forecast (bars = 80% empirical interval)",
                      yaxis_title="%")
    st.plotly_chart(fig, use_container_width=True)
    rsel = st.selectbox("Walk-forward check for region", sorted(wf.region.unique()))
    s = wf[wf.region == rsel]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=s.target_year, y=s.target, name="actual", mode="lines+markers", line_color="black"))
    for c in [c for c in s.columns if c.startswith("pred_")]:
        fig.add_trace(go.Scatter(x=s.target_year, y=s[c], name=c[5:], mode="lines+markers",
                                 line=dict(dash="dash" if c[5:] in ("Persistence", "Region mean") else "solid")))
    fig.update_layout(title=f"{rsel}: out-of-sample predictions", yaxis_title="%")
    st.plotly_chart(fig, use_container_width=True)
    st.subheader("Leakage check")
    st.dataframe(pd.DataFrame(fs["leakage"]), hide_index=True, use_container_width=True)
    st.caption("A random K-fold split puts future years into training and makes the error look smaller than it "
               "really is; the scaler fitted on all years also changes the result. The reported numbers use "
               "the correct walk-forward setup.")
    st.subheader("Task 3: will poverty rise next year? (classification)")
    st.dataframe(pd.DataFrame(fs["classification"]), hide_index=True, use_container_width=True)

# ------------------------------------------------------------------ 6. data & SQL
with tabs[5]:
    st.subheader("Indicator catalog")
    st.dataframe(M, hide_index=True, use_container_width=True)
    st.subheader("Run a saved SQL query")
    text = (ROOT / "sql" / "queries.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- name:\s*(\S+)\s*$", text, flags=re.M)
    queries = {n: b.strip() for n, b in zip(parts[1::2], parts[2::2])}
    qn = st.selectbox("Query", list(queries))
    st.code(queries[qn], language="sql")
    st.dataframe(q(queries[qn]), hide_index=True, use_container_width=True)
    st.subheader("Data quality")
    st.dataframe(read_csv(PROCESSED / "cleaning_log.csv"), hide_index=True, use_container_width=True)
    cc = read_csv(PROCESSED / "crosscheck_xlsx_vs_json.csv")
    st.caption(f"Cross-check Excel vs Open Data API: {len(cc)} pairs, max abs difference {cc.abs_diff.max():.3f}.")
    st.subheader("Download")
    st.download_button("Regional data (long CSV)", L.to_csv(index=False).encode("utf-8"), "urbanpulse_regional_long.csv")
    st.image(str(ROOT / "reports" / "figures" / "db_schema.png"), caption="Database schema")
