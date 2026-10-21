#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""分析：从 dwd 派生的城市级指标、二维分箱、季节节律与城市分型。

只因为"分析口径变了"而改（AGENTS.md 第 2 条）。
本模块只算数、不画图：图在 notebook 里出，数字在这里算——
这样报告里引用的每个数都能指到函数，图换个样式也不用重算。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, ingest

# 纬度带：|lat| < 23.5 为热带，其余按南北分温带
TROPIC_LAT = 23.5

# 季节（北半球口径；南半球月份要 +6）
SEASON_OF_MONTH = {
    12: "冬", 1: "冬", 2: "冬",
    3: "春", 4: "春", 5: "春",
    6: "夏", 7: "夏", 8: "夏",
    9: "秋", 10: "秋", 11: "秋",
}


def load_panel() -> pd.DataFrame:
    """读 dwd，只留分析总体（185 城）与整月分析窗。

    两个筛选都在这里做，别在 notebook 里各写一遍——口径只能有一处。
    """
    df = ingest.connect()
    try:
        dwd = pd.read_sql(f"SELECT * FROM {_dwd_table()}", df)
    finally:
        df.close()

    dwd["obs_time_local"] = pd.to_datetime(dwd["obs_time_local"], errors="coerce")
    # SQLite 没有布尔类型，写进去是 0/1，读回来要还原，否则 df[df["in_panel"]] 会当成取列
    for col in ("in_panel", "flag_physics", "flag_vis", "flag_feelslike",
                "flag_astro", "precip_trace"):
        if col in dwd.columns:
            dwd[col] = dwd[col].astype(bool)

    dwd = dwd[dwd["in_panel"]]
    win = (dwd["obs_time_local"] >= config.ANALYSIS_START) & \
          (dwd["obs_time_local"] <= config.ANALYSIS_END)
    return dwd[win].copy()


def _dwd_table() -> str:
    from . import clean
    return clean.DWD_TABLE


def kde1d(x, grid, bw: float | None = None) -> np.ndarray:
    """一维高斯核密度估计。

    自己实现而不用 scipy.stats.gaussian_kde：只为了画一条密度曲线，
    不值得给项目加一个依赖；样本几百个时两者结果肉眼无差别。
    带宽用 Silverman 经验公式。
    """
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.zeros_like(grid, dtype=float)
    if bw is None:
        sd = float(np.std(x, ddof=1))
        bw = 1.06 * sd * len(x) ** (-1 / 5) if sd > 0 else 1.0
    z = (grid[:, None] - x[None, :]) / bw
    return np.exp(-0.5 * z ** 2).sum(axis=1) / (len(x) * bw * np.sqrt(2 * np.pi))


def lat_band(lat: pd.Series) -> pd.Series:
    """纬度带：热带 / 北温带 / 南温带。"""
    return pd.Series(
        np.where(lat.abs() < TROPIC_LAT, "热带",
                 np.where(lat > 0, "北温带", "南温带")),
        index=lat.index,
    )


def city_stats(df: pd.DataFrame) -> pd.DataFrame:
    """每城一行：偏离水平、离散度、极端占比、气候背景。

    ΔT 用**日级中位数再取中位数**：先把一天内的多条快照压成一天一个值，
    再对天数取中位——这样同刻冲突和观测时刻漂移都不会放大。
    """
    d = df.assign(date=df["obs_time_local"].dt.date)
    d["delta_at"] = d["at_c"] - d["temp_c"]      # 复算口径，用于稳健性检验

    daily = d.groupby(["country", "city", "date"], as_index=False).agg(
        delta_t=("delta_t", "median"),
        delta_at=("delta_at", "median"),
        temp_c=("temp_c", "median"),
        humidity=("humidity", "median"),
        wind_kph=("wind_kph", "median"),
        precip_mm=("precip_mm", "sum"),
    )

    g = daily.groupby(["country", "city"]).agg(
        n_days=("date", "nunique"),
        dt_med=("delta_t", "median"),
        dt_p10=("delta_t", lambda s: s.quantile(0.10)),
        dt_p90=("delta_t", lambda s: s.quantile(0.90)),
        dt_at_med=("delta_at", "median"),
        share_gt5=("delta_t", lambda s: float((s > 5).mean())),
        temp_mean=("temp_c", "mean"),
        humidity_mean=("humidity", "mean"),
        wind_mean=("wind_kph", "mean"),
        precip_total=("precip_mm", "sum"),
    ).reset_index()

    g["dt_range"] = g["dt_p90"] - g["dt_p10"]
    g["lat"] = d.groupby(["country", "city"])["lat"].first().values
    g["lon"] = d.groupby(["country", "city"])["lon"].first().values
    g["band"] = lat_band(g["lat"])
    g["dt_gap"] = g["dt_med"] - g["dt_at_med"]      # 两个口径的差
    return g.sort_values("dt_med", ascending=False).reset_index(drop=True)


def grid_2d(df: pd.DataFrame, temp_bins: int = 12, hum_bins: int = 10) -> pd.DataFrame:
    """温度 × 湿度 的二维分箱，返回每格的中位 ΔT 与样本数。

    只保留样本数 ≥30 的格子：格子太空时中位数没有意义。
    """
    d = df.dropna(subset=["temp_c", "humidity", "delta_t"]).copy()
    d["t_bin"] = pd.cut(d["temp_c"], bins=temp_bins)
    d["h_bin"] = pd.cut(d["humidity"], bins=hum_bins)
    g = d.groupby(["t_bin", "h_bin"], observed=True).agg(
        dt=("delta_t", "median"),
        n=("delta_t", "size"),
    ).reset_index()
    g = g[g["n"] >= 30]

    # 转成矩阵：行=温度，列=湿度
    mat = g.pivot(index="t_bin", columns="h_bin", values="dt")
    cnt = g.pivot(index="t_bin", columns="h_bin", values="n")
    return mat, cnt


def monthly_by_band(df: pd.DataFrame) -> pd.DataFrame:
    """按月 × 纬度带的中位 ΔT。"""
    d = df.assign(month=df["obs_time_local"].dt.to_period("M").astype(str),
                  band=lat_band(df["lat"]))
    return (d.groupby(["month", "band"])["delta_t"]
            .median().unstack().sort_index())


def seasonal_by_band(df: pd.DataFrame) -> pd.DataFrame:
    """按季节 × 纬度带的中位 ΔT（季节按纬度换算，南半球加 6 个月）。"""
    m = df["obs_time_local"].dt.month
    southern = df["lat"] < 0
    adj = m.where(~southern, (m + 6 - 1) % 12 + 1)      # 南半球月份平移半年
    d = df.assign(season=adj.map(SEASON_OF_MONTH), band=lat_band(df["lat"]))
    order = ["春", "夏", "秋", "冬"]
    out = (d.groupby(["band", "season"])["delta_t"].median()
           .unstack().reindex(columns=order))
    return out.reindex(["北温带", "热带", "南温带"])


def _standardize(X: np.ndarray) -> np.ndarray:
    """按列标准化：(x − 均值) / 标准差。标准差为 0 的列原样保留。"""
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd == 0] = 1.0
    return (X - mu) / sd


def _kmeans(X: np.ndarray, k: int, seed: int = 0,
            n_init: int = 20, max_iter: int = 300) -> np.ndarray:
    """k-means，k-means++ 初始化，取多起点里 inertia 最小的那次。

    自己实现而不是用 sklearn：185 个点、4 维，二十行就够，
    换来的是整个项目只依赖 pandas / numpy / matplotlib——
    别人在自己的 Jupyter 里跑，不用额外装包。
    """
    rng = np.random.default_rng(seed)
    best_inertia, best_labels = np.inf, None

    for _ in range(n_init):
        # k-means++：第一个中心随机，之后按距离平方的概率挑，收敛更快也更稳
        centers = [X[rng.integers(len(X))]]
        for _ in range(k - 1):
            d2 = np.min(((X[:, None, :] - np.array(centers)[None, :, :]) ** 2).sum(-1), axis=1)
            total = d2.sum()
            if total <= 0:
                centers.append(X[rng.integers(len(X))])
            else:
                centers.append(X[rng.choice(len(X), p=d2 / total)])
        centers = np.array(centers, dtype=float)

        labels = np.zeros(len(X), dtype=int)
        for _ in range(max_iter):
            d = ((X[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
            new_labels = d.argmin(axis=1)
            new_centers = np.array([
                X[new_labels == j].mean(axis=0) if (new_labels == j).any() else centers[j]
                for j in range(k)
            ])
            if np.array_equal(new_labels, labels) and np.allclose(new_centers, centers):
                labels, centers = new_labels, new_centers
                break
            labels, centers = new_labels, new_centers

        inertia = float(((X - centers[labels]) ** 2).sum())
        if inertia < best_inertia:
            best_inertia, best_labels = inertia, labels

    return best_labels


def cluster_cities(stats: pd.DataFrame, k: int = 4, seed: int = 0) -> pd.DataFrame:
    """按体感偏离的形态把城市分型。

    只用四个特征，都能从数据直接解释：
      偏离水平（中位 ΔT）、离散度（P90−P10）、湿度、风速。
    标准化后再聚类——否则"湿度 70"会把"ΔT 2.0"完全盖掉。
    """
    feats = ["dt_med", "dt_range", "humidity_mean", "wind_mean"]
    X = stats[feats].to_numpy(dtype=float)
    ok = ~np.isnan(X).any(axis=1)

    labels = _kmeans(_standardize(X[ok]), k=k, seed=seed)

    out = stats.copy()
    out["cluster"] = pd.NA
    out.loc[ok, "cluster"] = labels
    out["cluster"] = out["cluster"].astype("Int64")

    # 命名按"这一簇相对其他簇最突出的特征"，不用绝对阈值——
    # 阈值一改名字就变，而且不同 k 下同一阈值会给出重名。
    # 规则（按顺序，命中即止）：
    #   中位 ΔT < 0            → 干爽型（体感低于气温，对应原问题里的"干爽"）
    #   年均温 为各簇最高       → 高温型
    #   风速   为各簇最高       → 多风湿热型
    #   其余                   → 闷湿型（湿度高、风小）
    prof = out.dropna(subset=["cluster"]).groupby("cluster")[feats + ["temp_mean"]].mean()
    names = {}
    cold = [c for c in prof.index if prof.loc[c, "dt_med"] < 0]
    rest = [c for c in prof.index if c not in cold]

    for cid in cold:
        names[cid] = "干爽型"
    if rest:
        hottest = max(rest, key=lambda c: prof.loc[c, "temp_mean"])
        names[hottest] = "高温型"
        rest2 = [c for c in rest if c != hottest]
        if rest2:
            windiest = max(rest2, key=lambda c: prof.loc[c, "wind_mean"])
            names[windiest] = "多风湿热型"
            for cid in rest2:
                names.setdefault(cid, "闷湿型")

    # 兜底：还有没命名的，按 ΔT 从高到低补
    for cid in prof.index:
        names.setdefault(cid, f"类型{int(cid) + 1}")

    out["cluster_name"] = out["cluster"].map(names)
    return out


def cluster_profile(typed: pd.DataFrame) -> pd.DataFrame:
    """每型的画像：城市数、偏离水平、湿度、风速、代表城市。"""
    rows = []
    for name, part in typed.dropna(subset=["cluster_name"]).groupby("cluster_name"):
        top = part.nlargest(3, "dt_med")["city"].tolist()
        rows.append({
            "类型": name,
            "城市数": len(part),
            "中位 ΔT": part["dt_med"].median(),
            "湿度": part["humidity_mean"].median(),
            "风速": part["wind_mean"].median(),
            "年均温": part["temp_mean"].median(),
            "代表城市": "、".join(top),
        })
    return pd.DataFrame(rows).sort_values("中位 ΔT", ascending=False).reset_index(drop=True)


def headline_numbers(stats: pd.DataFrame) -> dict:
    """报告开篇要用的几个数，集中算一次，避免正文和图各算一遍。"""
    n = len(stats)
    return {
        "n_city": n,
        "n_hot": int((stats["dt_med"] > 0).sum()),
        "share_hot": float((stats["dt_med"] > 0).mean()),
        "dt_median": float(stats["dt_med"].median()),
        "dt_max_city": stats.iloc[0]["city"],
        "dt_max": float(stats.iloc[0]["dt_med"]),
        "dt_min_city": stats.iloc[-1]["city"],
        "dt_min": float(stats.iloc[-1]["dt_med"]),
        "n_gt5": int((stats["dt_med"] > 5).sum()),
        "gap_median": float(stats["dt_gap"].median()),
    }
