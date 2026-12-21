"""Step 5 - exploratory data analysis. Figures -> reports/figures/, tables -> reports/.

Questions:
  1. How did poverty change in every region 2013-2024?
  2. How unequal are regions (GRP per capita, wages) and is the gap closing?
  3. Which indicators move together with poverty?
  4. How different is the economic structure of the regions?
  5. Are there gaps, outliers or breaks in the data?
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from config import FIG, ROOT
from data import REGION_ORDER, load_national, load_panel, read_sql

sns.set_theme(style="whitegrid", context="notebook")
PALETTE = dict(zip(REGION_ORDER, sns.color_palette("tab10", len(REGION_ORDER))))
NAMES = {}


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / name, dpi=140)
    plt.close(fig)
    print("  saved", name)


def main():
    p = load_panel()
    NAMES.update(dict(zip(p.region_code, p.region)))
    nat = read_sql("SELECT year, value FROM v_regional_long WHERE region_code='KGZ' AND indicator='poverty_rate' "
                   "AND year BETWEEN 2013 AND 2024")

    # 1. poverty over time
    fig, ax = plt.subplots(figsize=(11, 6))
    for c in REGION_ORDER:
        d = p[p.region_code == c]
        ax.plot(d.year, d.poverty_rate, marker="o", ms=4, label=NAMES[c], color=PALETTE[c])
    ax.plot(nat.year, nat.value, color="black", lw=3, ls="--", label="Kyrgyz Republic")
    ax.set(title="Poverty rate by region, 2013-2024 (NSC KR)", xlabel="", ylabel="% of population below poverty line")
    ax.legend(ncol=2, fontsize=9)
    save(fig, "eda_01_poverty_trends.png")

    # 2. heatmap region x year
    hm = p.pivot(index="region_code", columns="year", values="poverty_rate").loc[REGION_ORDER]
    hm.index = [NAMES[c] for c in hm.index]
    fig, ax = plt.subplots(figsize=(12, 5))
    sns.heatmap(hm, annot=True, fmt=".0f", cmap="Reds", cbar_kws={"label": "%"}, ax=ax)
    ax.set(title="Poverty rate, % (region x year)", xlabel="", ylabel="")
    save(fig, "eda_02_poverty_heatmap.png")

    # 3. inequality: GRP per capita and wage relative to national
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    for c in REGION_ORDER:
        d = p[p.region_code == c]
        axes[0].plot(d.year, d.grp_per_capita, marker="o", ms=3, color=PALETTE[c], label=NAMES[c])
        axes[1].plot(d.year, d.wage_to_national, marker="o", ms=3, color=PALETTE[c], label=NAMES[c])
    axes[0].set(yscale="log", title="GRP per capita, thous. som (log scale, current prices)", xlabel="")
    axes[1].axhline(100, color="black", ls="--")
    axes[1].set(title="Average wage, % of national average", xlabel="")
    axes[1].legend(fontsize=8, ncol=2)
    save(fig, "eda_03_inequality.png")

    # coefficient of variation of GRP per capita across regions -> convergence?
    cv = p.groupby("year").agg(grp_cv=("grp_per_capita", lambda s: s.std() / s.mean()),
                               wage_cv=("avg_wage", lambda s: s.std() / s.mean()),
                               poverty_sd=("poverty_rate", "std")).round(3)
    cv.to_csv(ROOT / "reports" / "eda_regional_dispersion.csv")

    # 4. correlation with poverty (Spearman, pooled region-years)
    cols = ["poverty_rate", "grp_per_capita", "avg_wage", "wage_to_national", "income_ratio", "unemployment_rate",
            "investment_per_capita", "retail_per_capita", "industry_per_capita", "fdi_per_capita",
            "housing_m2_per_1000", "crimes_per_10k", "birth_rate", "natural_increase", "grp_share_agri",
            "grp_share_manuf", "grp_share_trade", "grp_share_mining", "real_wage_growth"]
    corr = p[cols].corr(method="spearman")
    fig, ax = plt.subplots(figsize=(13, 11))
    mask = np.triu(np.ones_like(corr, dtype=bool), 1)
    sns.heatmap(corr, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r", center=0, vmin=-1, vmax=1,
                annot_kws={"size": 7}, ax=ax)
    ax.set_title("Spearman correlation, 9 regions x 12 years (pooled)")
    save(fig, "eda_04_correlation.png")
    corr["poverty_rate"].drop("poverty_rate").sort_values().round(3).to_csv(
        ROOT / "reports" / "eda_corr_with_poverty.csv")

    # within-region correlation (removes the fixed differences between regions)
    demeaned = p[cols].groupby(p.region_code).transform(lambda s: s - s.mean())
    within = demeaned.corr(method="pearson")["poverty_rate"].drop("poverty_rate")
    pd.DataFrame({"pooled_spearman": corr["poverty_rate"].drop("poverty_rate"),
                  "within_region_pearson": within}).round(3).sort_values("pooled_spearman").to_csv(
        ROOT / "reports" / "eda_corr_pooled_vs_within.csv")

    # 5. scatter GRP per capita vs poverty
    fig, ax = plt.subplots(figsize=(9, 6))
    for c in REGION_ORDER:
        d = p[p.region_code == c]
        ax.scatter(d.grp_per_capita, d.poverty_rate, color=PALETTE[c], label=NAMES[c], s=35)
        last = d[d.year == d.year.max()]
        ax.annotate(c, (last.grp_per_capita.iloc[0], last.poverty_rate.iloc[0]), fontsize=8)
    ax.set(xscale="log", xlabel="GRP per capita, thous. som (log)", ylabel="Poverty rate, %",
           title="Richer region does not always mean less poverty (2013-2024)")
    ax.legend(fontsize=8)
    save(fig, "eda_05_grp_vs_poverty.png")

    # 6. GRP structure 2024
    sh = [c for c in p.columns if c.startswith("grp_share_")]
    s24 = p[p.year == 2024].set_index("region_code")[sh].loc[REGION_ORDER]
    s24["other"] = 100 - s24.sum(axis=1)
    s24.columns = [c.replace("grp_share_", "") for c in s24.columns]
    s24.index = [NAMES[c] for c in s24.index]
    fig, ax = plt.subplots(figsize=(12, 6))
    s24.plot.barh(stacked=True, ax=ax, colormap="tab20", width=0.8)
    ax.set(title="Structure of GRP by activity, 2024 (% of GRP)", xlabel="%", ylabel="")
    ax.legend(bbox_to_anchor=(1.01, 1), loc="upper left", fontsize=9)
    save(fig, "eda_06_grp_structure_2024.png")

    # 7. distributions (boxplots by region) of key indicators
    key = ["poverty_rate", "unemployment_rate", "real_wage_growth", "grp_real_growth"]
    fig, axes = plt.subplots(1, 4, figsize=(18, 5))
    for ax, k in zip(axes, key):
        sns.boxplot(data=p, x="region_code", y=k, order=REGION_ORDER, ax=ax, color="#9ec5e8")
        ax.set(title=k, xlabel="")
        ax.tick_params(axis="x", rotation=60)
    save(fig, "eda_07_distributions.png")

    # 8. national context (World Bank) vs national poverty
    wb = load_national()
    m = wb.merge(nat.rename(columns={"value": "poverty_kgz"}), on="year")
    fig, ax1 = plt.subplots(figsize=(10, 5))
    ax1.plot(m.year, m.poverty_kgz, "k-o", label="Poverty rate, % (NSC)")
    ax1.plot(m.year, m.remittances_gdp, "-s", color="tab:green", label="Remittances, % of GDP (World Bank)")
    ax1.plot(m.year, m.inflation_cpi, "-^", color="tab:red", label="Inflation, % (World Bank)")
    ax1.set(title="National context: poverty, remittances, inflation", xlabel="", ylabel="%")
    ax1.legend()
    save(fig, "eda_08_national_context.png")

    # 9. data quality: z-score outliers of year-to-year changes + population break
    chg = p.sort_values("year").groupby("region_code")[["poverty_rate", "population", "grp_per_capita"]].pct_change() * 100
    chg[["region_code", "year"]] = p[["region_code", "year"]]
    big = chg[(chg.population.abs() > 5)][["region_code", "year", "population"]]
    big.round(1).to_csv(ROOT / "reports" / "eda_population_breaks.csv", index=False)
    fig, ax = plt.subplots(figsize=(10, 5))
    for c in REGION_ORDER:
        d = p[p.region_code == c]
        ax.plot(d.year, d.population, marker="o", ms=3, color=PALETTE[c], label=NAMES[c])
    ax.axvline(2023.5, color="grey", ls=":")
    ax.text(2023.6, ax.get_ylim()[1] * 0.95, "2024: borders of Bishkek\nand Osh city changed", fontsize=8, va="top")
    ax.set(title="Resident population, thous. (data break in 2024)", xlabel="")
    ax.legend(fontsize=8, ncol=2)
    save(fig, "eda_09_population_break.png")

    # descriptive statistics
    desc = p[cols].describe().T.round(2)
    desc["missing"] = p[cols].isna().sum()
    desc.to_csv(ROOT / "reports" / "eda_describe.csv")
    print(desc[["mean", "std", "min", "max", "missing"]].to_string())
    print("\nregional dispersion by year:\n", cv.to_string())
    print("\npopulation jumps > 5%:\n", big.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
