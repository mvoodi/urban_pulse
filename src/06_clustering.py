"""Mining task 1 - clustering of regional development profiles.

Unit of analysis: region-year (9 regions x 12 years = 108 profiles), so we can
see whether a region stays in its group or moves between groups over time.

Methods  : K-Means (k chosen by silhouette) and Ward hierarchical clustering
Baseline : simple rule used in practice - split region-years into 3 groups by
           GRP per capita (terciles of the relative GRP per capita)
Metrics  : silhouette, Davies-Bouldin, Calinski-Harabasz on the SAME
           standardised feature space; agreement (ARI) between methods;
           stability (mean ARI over 50 bootstrap resamples)
Leakage  : clustering is unsupervised and descriptive; the scaler is fitted on
           all region-years because no prediction is made. Cluster labels are
           NOT used as a feature in the forecasting task (that would leak
           information from future years into the past).
"""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.cluster.hierarchy import dendrogram, linkage
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score,
                             silhouette_score)
from sklearn.preprocessing import StandardScaler

from config import FIG, PROCESSED, ROOT
from data import REGION_ORDER
from features import CLUSTER_FEATURES, cluster_matrix, relative_panel

SEED = 42


def scores(Z, labels):
    return {"silhouette": silhouette_score(Z, labels),
            "davies_bouldin": davies_bouldin_score(Z, labels),
            "calinski_harabasz": calinski_harabasz_score(Z, labels)}


def name_clusters(raw):
    """human-readable names from the cluster means of the raw features"""
    names = {}
    for c, r in raw.iterrows():
        if r["grp_share_manuf"] > 30:
            n = "Industrial (gold processing) economy"
        elif r["grp_share_agri"] < 5 and r["rel_grp_pc"] > 180:
            n = "Capital: service metropolis"
        elif r["grp_share_agri"] < 5:
            n = "Regional trade city"
        else:
            n = "Agrarian oblasts"
        names[c] = n
    return names


def name_subclusters(raw):
    """names for the 3 agrarian sub-clusters from their mean raw profile"""
    names = {}
    ind = raw["grp_share_manuf"].idxmax()
    names[ind] = "Agro-industrial, higher output"
    rest = raw.drop(index=ind)["poverty_rate"].sort_values()
    names[rest.index[-1]] = "Agrarian, high poverty"
    for c in rest.index[:-1]:
        names[c] = "Agrarian, low output, lower poverty"
    return names


def main():
    df = relative_panel()
    X = cluster_matrix(df)
    assert not X.isna().any().any(), X.isna().sum()
    Z = StandardScaler().fit_transform(X)

    # ---- choose k
    rows = []
    for k in range(2, 8):
        km = KMeans(n_clusters=k, n_init=50, random_state=SEED).fit(Z)
        rows.append({"k": k, "inertia": km.inertia_, **scores(Z, km.labels_)})
    ksel = pd.DataFrame(rows)
    ksel.round(4).to_csv(ROOT / "reports" / "cluster_k_selection.csv", index=False)
    # k=2 usually wins silhouette by splitting Bishkek off; we need >= 3 groups to be useful,
    # so we pick the best silhouette among k >= 3 and report k=2 as well.
    k = int(ksel[ksel.k >= 3].sort_values("silhouette", ascending=False).iloc[0]["k"])

    fig, ax1 = plt.subplots(figsize=(8, 4.5))
    ax1.plot(ksel.k, ksel.inertia, "o-", color="tab:blue")
    ax1.set(xlabel="k", ylabel="inertia (within-cluster SS)", title=f"Choosing k (selected k = {k})")
    ax2 = ax1.twinx()
    ax2.plot(ksel.k, ksel.silhouette, "s--", color="tab:red")
    ax2.set_ylabel("silhouette", color="tab:red")
    fig.tight_layout(); fig.savefig(FIG / "cl_01_choose_k.png", dpi=140); plt.close(fig)

    # ---- final models
    km = KMeans(n_clusters=k, n_init=100, random_state=SEED).fit(Z)
    ward = AgglomerativeClustering(n_clusters=k, linkage="ward").fit(Z)
    base = pd.qcut(df["rel_grp_pc"], 3, labels=False).values  # baseline: GRP pc terciles
    base_k = pd.qcut(df["rel_grp_pc"], k, labels=False).values  # same number of groups as K-Means

    res = pd.DataFrame([
        {"method": f"Baseline: GRP per capita terciles (3 groups)", **scores(Z, base)},
        {"method": f"Baseline: GRP per capita quantiles ({k} groups)", **scores(Z, base_k)},
        {"method": f"K-Means (k={k})", **scores(Z, km.labels_)},
        {"method": f"Ward hierarchical (k={k})", **scores(Z, ward.labels_)},
    ])
    res["note"] = ["higher silhouette / CH and lower DB = better separated groups"] + [""] * 3

    # stability: bootstrap region-years, refit, compare labels on the sampled rows
    rng = np.random.default_rng(SEED)
    ari_boot = []
    for _ in range(50):
        idx = rng.choice(len(Z), len(Z), replace=True)
        lab = KMeans(n_clusters=k, n_init=10, random_state=int(rng.integers(1e6))).fit_predict(Z[idx])
        ari_boot.append(adjusted_rand_score(km.labels_[idx], lab))
    stability = {"kmeans_bootstrap_ari_mean": float(np.mean(ari_boot)),
                 "kmeans_bootstrap_ari_std": float(np.std(ari_boot)),
                 "ari_kmeans_vs_ward": float(adjusted_rand_score(km.labels_, ward.labels_)),
                 "ari_kmeans_vs_baseline_quantiles": float(adjusted_rand_score(km.labels_, base_k))}
    res.round(4).to_csv(ROOT / "reports" / "cluster_evaluation.csv", index=False)

    # ---- interpret
    df["cluster"] = km.labels_
    prof_z = pd.DataFrame(Z, columns=X.columns).groupby(km.labels_).mean()
    names = name_clusters(X.assign(**{c: df[c] for c in X.columns}).groupby(km.labels_).mean())
    df["cluster_name"] = df.cluster.map(names)

    # ---- stage 2: drill down into the largest (agrarian) cluster.
    # Stage 1 mostly separates the special units (capital, Kumtor region, Osh city);
    # the 6 agrarian oblasts are similar to each other, so we cluster them again
    # in their own standardised space to see sub-types and movements between them.
    big = df.cluster.value_counts().idxmax()
    sub = df[df.cluster == big].copy()
    Xs = cluster_matrix(sub)
    Zs = StandardScaler().fit_transform(Xs)
    rows2 = []
    for k2 in range(2, 6):
        lab = KMeans(n_clusters=k2, n_init=50, random_state=SEED).fit_predict(Zs)
        rows2.append({"k": k2, **scores(Zs, lab)})
    ksel2 = pd.DataFrame(rows2)
    ksel2.round(4).to_csv(ROOT / "reports" / "cluster_stage2_k_selection.csv", index=False)
    # Silhouette keeps rising with k here because at k ~ 5-6 every oblast becomes its own
    # cluster (profiles of a region change little over time). That is a finding in itself,
    # but not a useful grouping, so for interpretation we fix k2 = 3 and report the full curve.
    k2 = 3
    km2 = KMeans(n_clusters=k2, n_init=100, random_state=SEED).fit(Zs)
    base2 = pd.qcut(sub["rel_grp_pc"], k2, labels=False).values
    res2 = pd.DataFrame([{"method": f"Stage 2 baseline: GRP per capita quantiles ({k2} groups)", **scores(Zs, base2)},
                         {"method": f"Stage 2 K-Means (k={k2})", **scores(Zs, km2.labels_)}])
    sub_names = name_subclusters(sub.groupby(km2.labels_)[["poverty_rate", "grp_share_manuf"]].mean())
    sub["sub_cluster_name"] = [sub_names[l] for l in km2.labels_]
    df["detail_cluster"] = df["cluster_name"]
    df.loc[sub.index, "detail_cluster"] = sub["sub_cluster_name"]
    prof2 = sub.groupby("sub_cluster_name")[list(CLUSTER_FEATURES)].mean().round(1)
    prof2["n_region_years"] = sub.groupby("sub_cluster_name").size()
    prof2["regions"] = sub.groupby("sub_cluster_name")["region_code"].agg(lambda s: ", ".join(sorted(set(s))))
    prof2.to_csv(ROOT / "reports" / "cluster_stage2_profiles.csv")
    switches = (sub.sort_values("year").groupby("region_code")["sub_cluster_name"]
                .agg(lambda s: int((s != s.shift()).sum() - 1)))
    prof_raw = df.groupby("cluster_name")[list(CLUSTER_FEATURES)].mean().round(1)
    prof_raw["n_region_years"] = df.groupby("cluster_name").size()
    prof_raw.to_csv(ROOT / "reports" / "cluster_profiles.csv")

    detail_names = sorted(df.detail_cluster.unique())
    df["detail_id"] = df.detail_cluster.map({n: i for i, n in enumerate(detail_names)})
    traj = df.pivot(index="region_code", columns="year", values="detail_id").loc[REGION_ORDER]
    traj_named = df.pivot(index="region", columns="year", values="detail_cluster")
    traj_named.to_csv(ROOT / "reports" / "cluster_trajectories.csv")
    df[["region_code", "region", "year", "cluster", "cluster_name", "detail_cluster"]].to_csv(
        PROCESSED / "clusters.csv", index=False)

    # figures: profile heatmap, trajectories, PCA, dendrogram
    fig, ax = plt.subplots(figsize=(12, 3.8))
    pz = prof_z.copy(); pz.index = [names[i] for i in pz.index]
    sns.heatmap(pz, annot=True, fmt=".1f", cmap="RdBu_r", center=0, ax=ax)
    ax.set_title("Cluster profiles (mean z-score of each feature)")
    fig.tight_layout(); fig.savefig(FIG / "cl_02_profiles.png", dpi=140); plt.close(fig)

    fig, ax = plt.subplots(figsize=(12, 4.5))
    nd = len(detail_names)
    tcmap = sns.color_palette("Set2", nd)
    sns.heatmap(traj, cmap=tcmap, cbar=False, linewidths=0.5, annot=traj.map(lambda v: str(int(v))), fmt="", ax=ax)
    ax.set_title("Development trajectory: (sub-)cluster of each region by year")
    handles = [plt.Rectangle((0, 0), 1, 1, color=tcmap[i]) for i in range(nd)]
    ax.legend(handles, [f"{i}: {n}" for i, n in enumerate(detail_names)], bbox_to_anchor=(1.01, 1),
              loc="upper left", fontsize=8)
    fig.tight_layout(); fig.savefig(FIG / "cl_03_trajectories.png", dpi=140); plt.close(fig)

    pca = PCA(n_components=2, random_state=SEED).fit(Z)
    P = pca.transform(Z)
    cmap = sns.color_palette("Set2", k)
    fig, ax = plt.subplots(figsize=(10, 7))
    for c in range(k):
        m = km.labels_ == c
        ax.scatter(P[m, 0], P[m, 1], s=40, color=cmap[c], label=names[c])
    for code in REGION_ORDER:
        m = (df.region_code == code).values
        ax.plot(P[m, 0], P[m, 1], color="grey", lw=0.6, alpha=0.6)
        last = np.where(m & (df.year == df.year.max()).values)[0][0]
        ax.annotate(code, P[last], fontsize=9, weight="bold")
    ev = pca.explained_variance_ratio_
    ax.set(xlabel=f"PC1 ({ev[0]:.0%} of variance)", ylabel=f"PC2 ({ev[1]:.0%})",
           title="Region-years in PCA space (lines = path of a region 2013-2024, label at 2024)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIG / "cl_04_pca.png", dpi=140); plt.close(fig)
    loadings = pd.DataFrame(pca.components_.T, index=X.columns, columns=["PC1", "PC2"]).round(3)
    loadings.to_csv(ROOT / "reports" / "cluster_pca_loadings.csv")

    # dendrogram on the 9 regions (mean profile over the last 3 years)
    recent = df[df.year >= 2022]
    Xr = cluster_matrix(recent).groupby(recent.region_code.values).mean()
    Zr = StandardScaler().fit_transform(Xr)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    dendrogram(linkage(Zr, "ward"), labels=Xr.index.tolist(), ax=ax)
    ax.set_title("Ward dendrogram of regions (average profile 2022-2024)")
    fig.tight_layout(); fig.savefig(FIG / "cl_05_dendrogram.png", dpi=140); plt.close(fig)

    summary = {"stage2": {"k": int(k2), "evaluation": res2.round(4).to_dict(orient="records"),
                          "cluster_switches_per_region": {k_: int(v) for k_, v in switches.items()}},
               "k": k, "features": list(CLUSTER_FEATURES), "names": {int(i): n for i, n in names.items()},
               "evaluation": res.drop(columns="note").round(4).to_dict(orient="records"), **stability,
               "pca_explained_variance": [float(v) for v in ev]}
    (ROOT / "reports" / "cluster_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(ksel.round(3).to_string(index=False))
    print(res.drop(columns="note").round(3).to_string(index=False))
    print(json.dumps(stability, indent=1))
    print(prof_raw.to_string())
    print(ksel2.round(3).to_string(index=False))
    print(res2.round(3).to_string(index=False))
    print(prof2.to_string())
    print("switches:", switches.to_dict())
    print(traj.to_string()); print(dict(enumerate(detail_names)))


if __name__ == "__main__":
    main()
