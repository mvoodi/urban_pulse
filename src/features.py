"""Feature engineering shared by the mining tasks.

Money values are in current prices and grow with inflation, so a raw
"GRP per capita = 100" means something different in 2013 and in 2024.
To compare region-years we use values RELATIVE to the national value of the
same year (national = 100). Shares, rates and ratios are used as they are.
"""
import numpy as np
import pandas as pd

from data import load_national, load_panel


def relative_panel():
    """region-year table with scale-free features (and the raw targets)"""
    p = load_panel(include_country=True)
    kgz = p[p.region_code == "KGZ"].set_index("year")
    reg = p[p.region_code != "KGZ"].copy()

    def rel(col, nat_col=None):
        nat = kgz[nat_col or col].reindex(reg.year).values
        return reg[col].values / nat * 100

    # national per-capita values computed from the national totals of the same tables
    kgz = kgz.assign(
        investment_per_capita=kgz.investment_fixed / kgz.population,
        retail_per_capita=kgz.retail_turnover / kgz.population,
        industry_per_capita=kgz.industrial_output / kgz.population,
        housing_m2_per_1000=kgz.housing_commissioned * 1000 / kgz.population,
    )
    reg["rel_grp_pc"] = rel("grp_per_capita")
    reg["rel_wage"] = reg["wage_to_national"]
    reg["rel_investment_pc"] = rel("investment_per_capita")
    reg["rel_retail_pc"] = rel("retail_per_capita")
    reg["rel_industry_pc"] = rel("industry_per_capita")
    reg["rel_housing"] = rel("housing_m2_per_1000")
    return reg.reset_index(drop=True)


# ---------------------------------------------------------------- clustering
CLUSTER_FEATURES = {
    # feature: transformation
    "rel_grp_pc": "log",          # economic output per person vs country
    "rel_wage": "none",           # wage level vs country
    "income_ratio": "none",       # household money income vs country (survey)
    "poverty_rate": "none",
    "unemployment_rate": "none",
    "rel_retail_pc": "log",       # consumption proxy
    "rel_investment_pc": "log",
    "grp_share_agri": "none",     # economic structure
    "grp_share_manuf": "none",
    "grp_share_trade": "none",
    "birth_rate": "none",         # demography
}


def cluster_matrix(df):
    X = pd.DataFrame(index=df.index)
    for f, t in CLUSTER_FEATURES.items():
        X[f] = np.log(df[f]) if t == "log" else df[f]
    return X


# ---------------------------------------------------------------- forecasting
TARGET = "poverty_rate"

# features observed in year t (used to predict poverty in year t+1)
LAG_FEATURES = [
    "poverty_rate", "unemployment_rate", "rel_grp_pc", "rel_wage", "income_ratio",
    "real_wage_growth", "grp_real_growth", "rel_retail_pc", "rel_investment_pc",
    "grp_share_agri", "grp_share_manuf", "grp_share_mining", "birth_rate",
]
NATIONAL_FEATURES = ["remittances_gdp", "inflation_cpi", "gdp_growth"]


def forecast_table(horizon=1):
    """one row per (region, t): features at t (and t-1), target = poverty at t+horizon.

    Leakage rules applied here:
      * every feature is taken from year t or earlier, the target from t+1
      * national context = World Bank values of year t (not t+1)
      * national poverty of t+1 is NOT used (it is an average of the targets)
    """
    reg = relative_panel().sort_values(["region_code", "year"])
    nat = load_national()
    g = reg.groupby("region_code")
    out = reg[["region_code", "region", "year"]].copy()
    for f in LAG_FEATURES:
        out[f] = reg[f]
    out["poverty_lag1"] = g[TARGET].shift(1)                    # poverty in t-1
    out["poverty_change"] = reg[TARGET] - out["poverty_lag1"]   # change t-1 -> t
    out["log_rel_grp_pc"] = np.log(out.pop("rel_grp_pc"))
    out = out.merge(nat[["year"] + NATIONAL_FEATURES], on="year", how="left")
    out["target_year"] = out["year"] + horizon
    out["target"] = g[TARGET].shift(-horizon).values
    # same-year (t+1) values - ONLY for the leakage demonstration, never in the real model
    for f in ["unemployment_rate", "income_ratio", "real_wage_growth"]:
        out[f"LEAK_{f}_next"] = g[f].shift(-horizon).values
    return out


def model_features(df):
    return [c for c in df.columns if c not in ("region_code", "region", "year", "target_year", "target")
            and not c.startswith("LEAK_")]
