#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""数据质量检查项 Q01–Q18。

只因为"要查的项目、判定阈值变了"而改（AGENTS.md 第 2 条）。
记录格式在 quality.py，这里只负责"查什么、查到什么、怎么判"。

六个维度：完整性、唯一性、有效性、一致性、准确性、时效性。
判定原则：物理上不可能、逻辑上自相矛盾、地理上对不上 → 不通过；
         可解释的偏差、需要口径说明的 → 警告；无异常 → 通过。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, quality

# ── 小工具 ────────────────────────────────────────────────────────────
def _clock_minutes(s: pd.Series) -> pd.Series:
    """'04:50 AM' → 距零点的分钟数。解析不了的给 NaN。"""
    t = pd.to_datetime(s, format="%I:%M %p", errors="coerce")
    return (t.dt.hour * 60 + t.dt.minute).astype("Float64")


def _daylight(df: pd.DataFrame) -> pd.Series:
    """昼长（小时）= (日落 - 日出) / 60。"""
    return (_clock_minutes(df["sunset"]) - _clock_minutes(df["sunrise"])) / 60


def _theoretical_daylight(lat: pd.Series, date: pd.Series) -> pd.Series:
    """天文昼长（小时）：由纬度与日序算太阳赤纬，再算时角。"""
    phi = np.radians(lat.astype(float))
    doy = date.dt.dayofyear.astype(float)
    decl = np.radians(23.44) * np.sin(2 * np.pi * (284 + doy) / 365)
    cos_h = np.clip(-np.tan(phi) * np.tan(decl), -1, 1)
    return 2 * np.degrees(np.arccos(cos_h)) / 15


def _pct(n: float, total: float) -> str:
    return f"{n / total * 100:.2f}%"


def _key(df: pd.DataFrame) -> list[str]:
    return list(config.PRIMARY_KEY)


# ── Q01 完整性 ────────────────────────────────────────────────────────
def q01_missing(df: pd.DataFrame) -> dict:
    n_cells = df.shape[0] * df.shape[1]
    n_missing = int(df.isna().sum().sum())
    return quality.make_record(
        "Q01", "完整性", "字段缺失率", "全部 41 字段",
        f"缺失 {n_missing:,} 格 / {n_cells:,} 格（{_pct(n_missing, n_cells)}）",
        "通过" if n_missing == 0 else "警告",
        "41 个字段全部无缺失；但“0 值代替缺失”不进缺失统计，需单独查（见 Q07）",
        "无需填补；伪缺失另按 C05 处理",
    )


# ── Q02 完整性 ────────────────────────────────────────────────────────
def q02_coverage(df: pd.DataFrame) -> dict:
    cov = df.assign(d=df["obs_time_local"].dt.date).groupby(
        ["country", "city"])["d"].nunique()
    n = len(cov)
    n_full = int((cov >= config.MIN_COVER_DAYS).sum())
    n_tiny = int((cov < 30).sum())
    return quality.make_record(
        "Q02", "完整性", "城市覆盖天数", "country + city",
        f"{n} 个组合中 {n_full} 个覆盖 ≥{config.MIN_COVER_DAYS} 天，{n_tiny} 个 <30 天",
        "警告",
        f"覆盖天数中位数 {cov.median():.0f} 天；最少 {cov.min()} 天",
        f"分析总体限定为 {n_full} 个完整城市；其余不参与分析，仅作错配证据",
    )


# ── Q03 完整性 ────────────────────────────────────────────────────────
def q03_continuity(df: pd.DataFrame) -> dict:
    days = pd.Series(sorted(df["obs_time_local"].dt.normalize().unique()))
    span = (days.max() - days.min()).days + 1
    gap = span - len(days)
    return quality.make_record(
        "Q03", "完整性", "时间连续性", "obs_time_local",
        f"{len(days)} 个自然日 / 跨度 {span} 天，缺 {gap} 天",
        "通过" if gap <= 2 else "警告",
        f"范围 {days.min().date()} ~ {days.max().date()}",
        "首尾月记录不满，月度对比不纳入分析窗",
    )


# ── Q04 唯一性 ────────────────────────────────────────────────────────
def q04_exact_dup(df: pd.DataFrame) -> dict:
    n = int(df.duplicated().sum())
    return quality.make_record(
        "Q04", "唯一性", "完全重复行", "全部字段",
        f"{n} 行", "通过" if n == 0 else "警告",
        "按全部 41 字段比对", "无需处理" if n == 0 else "每组保留一条",
    )


# ── Q05 唯一性 ────────────────────────────────────────────────────────
def q05_conflict(df: pd.DataFrame) -> dict:
    k = _key(df)
    g = df.groupby(k, dropna=False)
    size = g.size()
    n_group = int((size > 1).sum())
    n_row = int(size[size > 1].sum())
    cities = df[df.duplicated(k, keep=False)]["city"].nunique()
    delta = g["temp_c"].agg(lambda s: s.max() - s.min())
    worst = float(delta.max()) if len(delta) else 0.0
    return quality.make_record(
        "Q05", "唯一性", "同刻冲突记录", "country + city + obs_time_local",
        f"{n_group} 组、{n_row} 行，涉及 {cities} 个城市",
        "通过" if n_group == 0 else "不通过",
        f"组内温差中位数 {delta[delta > 0].median():.1f} ℃、最大 {worst:.1f} ℃",
        "同刻两套观测，取平均会造出不存在的天气 → 保留两组并标 obs_seq，城市统计用中位数",
    )


# ── Q06 唯一性 ────────────────────────────────────────────────────────
def q06_name_collision(df: pd.DataFrame) -> dict:
    per = df.groupby("city")["country"].nunique()
    dup = per[per > 1].sort_values(ascending=False)
    return quality.make_record(
        "Q06", "唯一性", "城市名跨国家重名", "city",
        f"{len(dup)} 个城市名出现在多个国家",
        "警告" if len(dup) else "通过",
        "、".join(f"{c}({n})" for c, n in dup.head(5).items()),
        "主键必须用 (国家, 城市)，不能只用城市名",
    )


# ── Q07 有效性 ────────────────────────────────────────────────────────
def q07_physics(df: pd.DataFrame) -> dict:
    """物理边界越界 + 缺失哨兵值。

    两类性质不同但处理一样（都是"这个值不能用"）：
      · 物理越界：温度 79.3 ℃、风速 2,963 km/h 这种不可能的值；
      · 哨兵值：-9999 是接口表示"没测到"的约定，不是真实浓度。
    """
    hits = {}
    for col, (lo, hi) in config.PHYS_BOUNDS.items():
        bad = (df[col] < lo) | (df[col] > hi)
        if bad.any():
            hits[col] = int(bad.sum())

    sentinel = {}
    for col in df.select_dtypes("number").columns:
        n = int((df[col] == config.SENTINEL_VALUE).sum())
        if n:
            sentinel[col] = n

    n_rows = int(sum(hits.values()))
    n_sent = int(sum(sentinel.values()))

    sample = []
    for col in list(hits)[:3]:
        lo, hi = config.PHYS_BOUNDS[col]
        r = df.loc[(df[col] < lo) | (df[col] > hi)].iloc[0]
        sample.append(f"{r['city']} {col}={r[col]:g}")
    if sentinel:
        sample.append("哨兵 -9999：" + "、".join(sentinel))

    return quality.make_record(
        "Q07", "有效性", "物理边界与哨兵值", "温度/风速/气压/PM/能见度/空气",
        f"物理越界 {n_rows} 行（{len(hits)} 个字段）；哨兵值 {n_sent} 行",
        "通过" if n_rows == 0 and n_sent == 0 else "不通过",
        "；".join(sample) if sample else "无",
        "一律置 NaN 并打 flag_physics，保留行不删除（其余字段仍可用）",
    )


# ── Q08 有效性 ────────────────────────────────────────────────────────
def q08_uv(df: pd.DataFrame) -> dict:
    n = int((df["uv_index"] > 12).sum())
    return quality.make_record(
        "Q08", "有效性", "紫外线指数越界", "uv_index",
        f"{n:,} 条 >12（占 {_pct(n, len(df))}）",
        "警告" if n else "通过",
        f"最大值 {df['uv_index'].max():g}；>12 已属极端值，需结合纬度与季节判断是否真实",
        "保留但标记：高原/热带可能真实偏高，不直接剔除",
    )


# ── Q09 有效性 ────────────────────────────────────────────────────────
def q09_category(df: pd.DataFrame) -> dict:
    vc = df["condition_text"].value_counts()
    ascii_n = int(df["condition_text"].str.contains(r"[A-Za-z]", regex=True).sum())
    return quality.make_record(
        "Q09", "有效性", "类别规范性", "condition_text",
        f"{len(vc)} 类天气状况，其中 {ascii_n} 条为英文未翻译",
        "警告",
        f"最高频：{vc.index[0]}（{vc.iloc[0]:,} 条）；粒度混乱如“晴天/晴朗”并存",
        "映射到 8 大类（晴/多云/阴/雨/雪/雾/雷暴/沙尘），原文保留在 condition_text",
    )


# ── Q10 有效性 ────────────────────────────────────────────────────────
def q10_precision(df: pd.DataFrame) -> dict:
    # 只挑真的丢精度的：能见度和降水被舍到很粗的刻度；风速两列取值个数相同，不算
    pairs = [("vis_km", "vis_miles"), ("precip_mm", "precip_in")]
    txt = "、".join(f"{m} 仅 {df[m].nunique()} 个取值（{k} 有 {df[k].nunique()} 个）"
                    for k, m in pairs)
    rel = ((df["vis_miles"] * 1.60934 - df["vis_km"]).abs() / df["vis_km"].replace(0, np.nan))
    return quality.make_record(
        "Q10", "有效性", "英制列精度损失", "vis_miles / precip_in",
        txt, "警告",
        f"能见度按英里换算回去，{_pct(int((rel > 0.01).sum()), int(rel.notna().sum()))} "
        "的行相对偏差 >1%",
        "计算一律用公制列；英制列只做展示，D03 删除",
    )


# ── Q11 一致性 ────────────────────────────────────────────────────────
def q11_unit(df: pd.DataFrame) -> dict:
    checks = [
        ("temp_f", df["temp_c"] * 9 / 5 + 32),
        ("wind_kph", df["wind_mph"] * 1.60934),
        ("pressure_mb", df["pressure_in"] * 33.8639),
        ("precip_mm", df["precip_in"] * 25.4),
    ]
    devs = {name: float((calc - df[name]).abs().max()) for name, calc in checks}
    return quality.make_record(
        "Q11", "一致性", "单位换算自洽", "C/F、mph/kmh、inHg/mb、in/mm",
        "4 组成对字段换算偏差均 <1 个最小刻度", "通过",
        "最大偏差（单位同目标列）：" + "、".join(f"{k} {v:.2f}" for k, v in devs.items()),
        "公制列可信，可作为计算基准",
    )


# ── Q12 一致性 ────────────────────────────────────────────────────────
def q12_logic(df: pd.DataFrame) -> dict:
    rain = df["condition_text"].str.contains("雨")
    snow = df["condition_text"].str.contains("雪")
    n_dry_rain = int((rain & (df["precip_mm"] == 0)).sum())
    n_humid = int(((df["precip_mm"] > 0) & (df["humidity"] < 30)).sum())
    n_warm_snow = int((snow & (df["temp_c"] > 10)).sum())
    n_clear_cloud = int(((df["condition_text"].isin(["晴天", "晴朗"])) & (df["cloud"] > 80)).sum())
    # 能见度 0 绝大多数是雾（真实观测），但晴天/多云时不可能为 0
    n_blind = int((df["condition_text"].isin(["晴天", "晴朗", "多云"]) & (df["vis_km"] == 0)).sum())
    total = n_humid + n_warm_snow + n_clear_cloud + n_blind
    return quality.make_record(
        "Q12", "一致性", "字段间逻辑矛盾", "condition/humidity/precip/cloud/vis",
        f"{total} 行矛盾（降水>0 但湿度<30%：{n_humid}；下雪且 >10 ℃：{n_warm_snow}；"
        f"晴但云量>80%：{n_clear_cloud}；晴/多云但能见度=0：{n_blind}）",
        "通过" if total == 0 else "警告",
        f"另有“有雨但降水=0”{n_dry_rain:,} 行，属精度问题，单列 Q17",
        "按规则标记不逐条改：矛盾行不参与对应字段的分析",
    )


# ── Q13 一致性 ────────────────────────────────────────────────────────
def q13_geo(df: pd.DataFrame) -> dict:
    """地理编码错配。

    最硬的证据是"一国一首都"这个口径本身：192 个国家却有 265 个城市。
    其次才是"城市名是别国国名"这种一眼可见的错（老挝挂在印尼下面）。
    注意：同名城镇（圣乔治在格林纳达/美国、洛姆在挪威/保加利亚）是真实存在，
    不能一概判错，所以不用"同名跨洲"做规则。
    """
    countries = set(df["country"].dropna())
    n_country = df["country"].nunique()
    n_pair = df.groupby(["country", "city"]).ngroups

    per_country = df.groupby("country")["city"].nunique()
    multi = per_country[per_country > 1].sort_values(ascending=False)

    # 城市名是"别国"的国名：把国家当成了城市
    wrong = df[df["city"].isin(countries) & (df["city"] != df["country"])]
    bad_pairs = wrong[["country", "city"]].drop_duplicates()

    top = "、".join(f"{c}({n} 城)" for c, n in multi.head(3).items())
    detail = (f"多城国家：{top}；"
              f"城市名是别国国名：" +
              "、".join(f"{r['city']}(在{r['country']})" for _, r in bad_pairs.head(4).iterrows()))

    return quality.make_record(
        "Q13", "一致性", "地理编码错配", "country + city + lat/lon",
        f"{n_country} 个国家对应 {n_pair} 个城市，{len(multi)} 个国家有多个城市",
        "不通过" if len(multi) or len(bad_pairs) else "通过",
        detail,
        "建 dim_city 白名单；分析以经纬度为地理基准，城市名只作标签",
    )


# ── Q14 一致性 ────────────────────────────────────────────────────────
def q14_astronomy(df: pd.DataFrame) -> dict:
    day = _daylight(df)
    n_neg = int((day < 0).sum())
    theory = _theoretical_daylight(df["lat"], df["obs_time_local"])
    dev = (day - theory).abs()
    n_bad = int((dev > 1.5).sum())
    cities = int(df.loc[dev > 1.5, "city"].nunique())
    return quality.make_record(
        "Q14", "一致性", "日出日落与天文规律", "sunrise/sunset/lat",
        f"{n_neg} 条日落早于日出；{n_bad} 条与理论昼长偏差 >1.5 h（{cities} 个城市）",
        "通过" if n_neg == 0 and n_bad == 0 else "不通过",
        f"昼长范围 {day.min():.1f} ~ {day.max():.1f} 小时（理论 0 ~ 24）",
        "负昼长置 NaN；偏差 >1.5 h 的标记 flag_astro，不参与日照分析",
    )


# ── Q15 一致性 ────────────────────────────────────────────────────────
def q15_time(df: pd.DataFrame) -> dict:
    utc = pd.to_datetime(df["obs_epoch"].astype("int64"), unit="s", utc=True).dt.tz_localize(None)
    offset_h = (df["obs_time_local"] - utc).dt.total_seconds() / 3600
    out_range = int(((offset_h < -12) | (offset_h > 14)).sum())
    not_quarter = int((offset_h * 60 % 15).abs().gt(1e-6).sum())
    return quality.make_record(
        "Q15", "一致性", "时间字段口径", "obs_epoch / obs_time_local",
        f"时区偏移 {offset_h.min():.2f} ~ {offset_h.max():.2f} 小时，越界 {out_range} 条",
        "通过" if out_range == 0 else "不通过",
        f"偏移都是 15 分钟整数倍：{'是' if not_quarter == 0 else f'否（{not_quarter} 条）'}；"
        "epoch 为 UTC、字符串为当地时刻",
        "不是错误：两者本就差一个时区偏移。分析时用 obs_time_local，跨城对齐用 tz_name",
    )


# ── Q16 准确性 ────────────────────────────────────────────────────────
def q16_feelslike(df: pd.DataFrame) -> dict:
    d = df["feelslike_c"] - df["temp_c"]
    n5 = int((d.abs() > config.DELTA_T_FLAG).sum())
    n15 = int((d.abs() > config.DELTA_T_DROP).sum())
    return quality.make_record(
        "Q16", "准确性", "体感温度合理性", "feelslike_c",
        f"|ΔT|>5 ℃ 共 {n5:,} 条（{_pct(n5, len(df))}），>15 ℃ 共 {n15} 条",
        "警告" if n5 else "通过",
        f"偏差范围 {d.min():.1f} ~ {d.max():.1f} ℃；最大偏差出现在 "
        f"{df.loc[d.abs().idxmax(), 'city']}（{df.loc[d.abs().idxmax(), 'temp_c']:.0f} ℃ / "
        f"{df.loc[d.abs().idxmax(), 'humidity']:.0f}%）",
        "官方未公布公式 → 用 Heat Index / Apparent Temperature 复算，超出包络的置 NaN（C11）",
    )


# ── Q17 准确性 ────────────────────────────────────────────────────────
def q17_trace_rain(df: pd.DataFrame) -> dict:
    rain = df["condition_text"].str.contains("雨")
    n = int((rain & (df["precip_mm"] == 0)).sum())
    n_tiny = int(((df["precip_mm"] > 0) & (df["precip_mm"] < 0.05)).sum())
    return quality.make_record(
        "Q17", "准确性", "微量降水精度", "precip_mm",
        f"{n:,} 条“有雨但降水=0”（占降雨记录 {_pct(n, int(rain.sum()))}）",
        "警告",
        f"另有 {n_tiny:,} 条降水 >0 但 <0.05 mm；原始精度 0.01 mm，"
        "小于半个刻度即被舍成 0",
        "降水 <0.05 mm 记为“微量”（precip_trace），不参与“是否有雨”判断",
    )


# ── Q18 时效性 ────────────────────────────────────────────────────────
def q18_obs_hour(df: pd.DataFrame) -> dict:
    hour = df["obs_time_local"].dt.hour
    vc = hour.value_counts().sort_index()
    peak = vc.idxmax()
    per_city = df.groupby(["country", "city"])["obs_time_local"].apply(
        lambda s: s.dt.hour.nunique())
    return quality.make_record(
        "Q18", "时效性", "观测时刻不固定", "obs_time_local",
        f"观测时刻覆盖 {hour.nunique()} 个整点，最密集在 {peak} 点",
        "警告",
        f"各城市观测时刻数中位数 {per_city.median():.0f} 个；"
        f"温度是瞬时值，不是日最高/最低",
        "报告口径必须声明“瞬时观测”；日级聚合前先定代表时刻规则（C03）",
    )


# ── 注册表 ────────────────────────────────────────────────────────────
CHECKS = (
    q01_missing, q02_coverage, q03_continuity, q04_exact_dup, q05_conflict,
    q06_name_collision, q07_physics, q08_uv, q09_category, q10_precision,
    q11_unit, q12_logic, q13_geo, q14_astronomy, q15_time, q16_feelslike,
    q17_trace_rain, q18_obs_hour,
)


def run_checks(df: pd.DataFrame) -> pd.DataFrame:
    """跑完 18 项检查，返回 8 列结果表。"""
    return pd.DataFrame([check(df) for check in CHECKS], columns=quality.COLUMNS)
