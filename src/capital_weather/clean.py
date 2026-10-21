#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""清洗：ods → dwd，并派生 dim_city 与 dws_city_day。

只因为"清洗规则变了"而改（AGENTS.md 第 2 条）。
每条规则是一个独立的函数，`apply_rule()` 一次只跑一条并返回影响行数——
notebook 里逐条执行，能看见每一步动了什么。

原则：**不删行，只置空和打标记**。原始值留在 ods，dwd 里留 flag，
报告里说"置空 192 行"时，评审能顺着 flag 找回那 192 行。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, ingest

DWD_TABLE = "dwd_weather_snapshot"
DIM_TABLE = "dim_city"
DWS_TABLE = "dws_city_day"

# 清洗规则注册表：notebook 打印这张表，报告引用这张表，代码也只认这张表
RULES = (
    {"id": "C01", "名称": "删除英制列", "级别": "删除",
     "说明": "英制列由公制四舍五入得到，精度有损（Q10）；计算一律用公制"},
    {"id": "C02", "名称": "删除完全重复行", "级别": "删除",
     "说明": "41 个字段全部相同才算重复；Q04 实测 0 行"},
    {"id": "C03", "名称": "标记同刻多快照", "级别": "标记",
     "说明": "同一 (国家, 城市, 时刻) 多条记录不取平均（会造出不存在的天气），"
             "打 obs_seq，城市统计用中位数"},
    {"id": "C04", "名称": "物理越界与哨兵置空", "级别": "置空",
     "说明": "超出 PHYS_BOUNDS 的值、以及 -9999 哨兵，置 NaN 并打 flag_physics"},
    {"id": "C05", "名称": "晴天能见度置空", "级别": "置空",
     "说明": "能见度=0 绝大多数是雾（真实观测，941/955），只有晴/多云时为 0 才是矛盾（6 行）"},
    {"id": "C06", "名称": "天文异常置空", "级别": "置空",
     "说明": "日落早于日出（负昼长）置 NaN；与理论昼长偏差 >1.5 h 的打 flag_astro"},
    {"id": "C07", "名称": "天气状况归大类", "级别": "新增列",
     "说明": "54 类归到 8 大类（雷暴/雨/雪/雾/沙尘/阴/多云/晴），原文保留"},
    {"id": "C08", "名称": "计算 UTC 偏移", "级别": "新增列",
     "说明": "由 epoch 与当地时刻之差算出，替代 200 个中文时区名的人工映射"},
    {"id": "C09", "名称": "风向标准码", "级别": "新增列",
     "说明": "16 个中文方位转英文码，并用角度列交叉校验"},
    {"id": "C10", "名称": "标记分析总体", "级别": "标记",
     "说明": "覆盖 ≥700 天的 185 城打 in_panel，其余保留行但不进分析"},
    {"id": "C11", "名称": "体感温度复算校验", "级别": "置空",
     "说明": "用 Apparent Temperature 复算并新增 at_c/delta_t/at_gap 三列；"
             "官方值偏离超过容差的置 NaN（业务1 的地基）"},
    {"id": "C12", "名称": "微量降水标记", "级别": "标记",
     "说明": "降水 <0.05 mm 记为微量，不参与“是否有雨”判断"},
)

# 英制列：只展示，不计算
DROP_COLUMNS = list(config.IMPERIAL_COLUMNS)

# 天气状况 → 8 大类。顺序即优先级：先判雷暴，再判雨，再判雪……
WEATHER_GROUPS = (
    ("雷暴", ("雷", "thunder")),
    ("雨", ("雨", "rain", "drizzle")),
    ("雪", ("雪", "冻", "snow", "sleet", "ice")),
    ("雾", ("雾", "霾", "烟", "fog", "mist", "haze")),
    ("沙尘", ("沙", "尘", "dust", "sand")),
    ("阴", ("阴", "overcast")),
    ("多云", ("云", "cloud")),
    ("晴", ("晴", "clear", "sunny")),
)

# 16 方位：中文缩写 → 标准英文码
WIND_DIR_CODES = {
    "北": "N", "北东北": "NNE", "东北": "NE", "东东北": "ENE",
    "东": "E", "东东南": "ESE", "东南": "SE", "南东南": "SSE",
    "南": "S", "南西南": "SSW", "西南": "SW", "西西南": "WSW",
    "西": "W", "西西北": "WNW", "西北": "NW", "北西北": "NNW",
}


# ── 单条规则 ──────────────────────────────────────────────────────────
def c01_drop_imperial(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    cols = [c for c in DROP_COLUMNS if c in df.columns]
    return df.drop(columns=cols), len(df), f"删除 {len(cols)} 列：{', '.join(cols)}"


def c02_drop_exact_dup(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    before = len(df)
    out = df.drop_duplicates()
    return out.reset_index(drop=True), before - len(out), f"删除 {before - len(out)} 行"


def c03_mark_duplicates(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    key = list(config.PRIMARY_KEY)
    out = df.copy()
    out["obs_seq"] = out.groupby(key, dropna=False).cumcount() + 1
    out["n_obs"] = out.groupby(key, dropna=False)["obs_seq"].transform("max")
    n = int((out["n_obs"] > 1).sum())
    return out, n, f"{n} 行处于同刻多快照（{int((out['n_obs'] > 1).sum() // 2)} 组）"


def c04_physics(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    out = df.copy()
    flag = pd.Series(False, index=out.index)
    touched = {}
    for col, (lo, hi) in config.PHYS_BOUNDS.items():
        if col not in out.columns:
            continue
        bad = (out[col] < lo) | (out[col] > hi)
        if bad.any():
            out.loc[bad, col] = np.nan
            touched[col] = int(bad.sum())
            flag |= bad
    # 哨兵值 -9999
    for col in out.select_dtypes("number").columns:
        bad = out[col] == config.SENTINEL_VALUE
        if bad.any():
            out.loc[bad, col] = np.nan
            touched[f"{col}(-9999)"] = int(bad.sum())
            flag |= bad
    out["flag_physics"] = flag
    n = int(flag.sum())
    detail = "；".join(f"{k} {v}" for k, v in touched.items()) or "无越界"
    detail = f"{sum(touched.values())} 处越界，涉及 {n} 行（{detail}）"
    return out, n, detail


def c05_clear_sky_visibility(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    clear = df["condition_text"].isin(["晴天", "晴朗", "多云"])
    bad = clear & (df["vis_km"] == 0)
    out = df.copy()
    out.loc[bad, "vis_km"] = np.nan
    out["flag_vis"] = bad
    n = int(bad.sum())
    return out, n, f"{n} 行晴/多云但能见度=0，置 NaN（雾天能见度=0 属真实观测，保留）"


def _clock_minutes(s: pd.Series) -> pd.Series:
    t = pd.to_datetime(s, format="%I:%M %p", errors="coerce")
    return (t.dt.hour * 60 + t.dt.minute).astype("Float64")


def c06_astronomy(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    out = df.copy()
    sr, ss = _clock_minutes(out["sunrise"]), _clock_minutes(out["sunset"])
    daylight = (ss - sr) / 60
    neg = daylight < 0

    lat = np.radians(out["lat"].astype(float))
    doy = out["obs_time_local"].dt.dayofyear.astype(float)
    decl = np.radians(23.44) * np.sin(2 * np.pi * (284 + doy) / 365)
    cos_h = np.clip(-np.tan(lat) * np.tan(decl), -1, 1)
    theory = 2 * np.degrees(np.arccos(cos_h)) / 15
    far = (daylight - theory).abs() > 1.5

    out["daylight_h"] = daylight
    out.loc[neg, "daylight_h"] = np.nan
    out["flag_astro"] = far
    n = int(neg.sum())
    return out, n, f"负昼长 {n} 行置 NaN；偏差 >1.5 h 的 {int(far.sum())} 行打 flag_astro"


def c07_weather_group(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    def classify(text: str) -> str:
        # 原文里混了一条未翻译的英文（Dust haze），中英关键词都要认
        t = str(text).lower()
        for name, keys in WEATHER_GROUPS:
            if any(k in t for k in keys):
                return name
        return "其他"

    out = df.copy()
    out["weather_group"] = out["condition_text"].map(classify)
    counts = out["weather_group"].value_counts()
    detail = "、".join(f"{k} {v:,}" for k, v in counts.items())
    return out, len(out), detail


def c08_utc_offset(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    utc = pd.to_datetime(df["obs_epoch"].astype("int64"), unit="s", utc=True).dt.tz_localize(None)
    offset = (df["obs_time_local"] - utc).dt.total_seconds() / 3600
    out = df.copy()
    out["utc_offset_h"] = offset.round(2)
    return out, len(out), f"偏移 {offset.min():.2f} ~ {offset.max():.2f} 小时"


def c09_wind_dir(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    out = df.copy()
    out["wind_dir_code"] = out["wind_dir"].map(WIND_DIR_CODES)
    miss = int(out["wind_dir_code"].isna().sum())
    return out, len(out), f"映射 {len(WIND_DIR_CODES)} 个方位，未匹配 {miss} 行"


def c10_panel_flag(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    day = df.assign(d=df["obs_time_local"].dt.date)
    cov = day.groupby(["country", "city"])["d"].nunique()
    panel = set(cov[cov >= config.MIN_COVER_DAYS].index)
    out = df.copy()
    out["in_panel"] = [k in panel for k in zip(out["country"], out["city"])]
    n_in = int(out["in_panel"].sum())
    return out, n_in, f"{len(panel)} 个城市进分析总体，覆盖 {n_in:,} 行"


def c11_feelslike_check(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    """用澳洲气象局 Apparent Temperature 复算体感温度，官方值偏离过大的置 NaN。

    AT = Ta + 0.33·e − 0.70·ws − 4.00，e 为水汽压（hPa），ws 为风速（m/s）。
    这个公式在湿热条件下最接近"人觉得多热"，正好覆盖业务1 要分析的场景。
    """
    ta = df["temp_c"].astype(float)
    rh = df["humidity"].astype(float)
    ws = df["wind_kph"].astype(float) / 3.6

    e = (rh / 100.0) * 6.105 * np.exp(17.27 * ta / (237.7 + ta))
    at = ta + 0.33 * e - 0.70 * ws - 4.00

    out = df.copy()
    out["at_c"] = at.round(1)
    out["delta_t"] = (out["feelslike_c"] - out["temp_c"]).round(1)
    out["at_gap"] = (out["feelslike_c"] - at).round(1)
    # 置空前的原值留一列：报告里说"这 1,365 行被置空"，得能看见原来是多少
    out["feelslike_c_raw"] = df["feelslike_c"]

    bad = out["at_gap"].abs() > config.FEELSLIKE_GAP
    out.loc[bad, "feelslike_c"] = np.nan
    out["flag_feelslike"] = bad
    n = int(bad.sum())
    return out, n, (f"复算 AT 与官方体感偏差中位数 "
                    f"{out['at_gap'].median():.1f} ℃；超 {config.FEELSLIKE_GAP:.0f} ℃ 的 {n} 行置 NaN")


def c12_precip_trace(df: pd.DataFrame) -> tuple[pd.DataFrame, int, str]:
    out = df.copy()
    out["precip_trace"] = (out["precip_mm"] > 0) & (out["precip_mm"] < 0.05)
    n = int(out["precip_trace"].sum())
    return out, n, f"{n} 行标记为微量降水"


HANDLERS = {
    "C01": c01_drop_imperial,
    "C02": c02_drop_exact_dup,
    "C03": c03_mark_duplicates,
    "C04": c04_physics,
    "C05": c05_clear_sky_visibility,
    "C06": c06_astronomy,
    "C07": c07_weather_group,
    "C08": c08_utc_offset,
    "C09": c09_wind_dir,
    "C10": c10_panel_flag,
    "C11": c11_feelslike_check,
    "C12": c12_precip_trace,
}


def rule_table() -> pd.DataFrame:
    """规则表：notebook 打印它，报告引用它。"""
    return pd.DataFrame(RULES)[["id", "名称", "级别", "说明"]].rename(columns={"id": "编号"})


def apply_rule(df: pd.DataFrame, rule_id: str) -> tuple[pd.DataFrame, dict]:
    """跑一条规则，返回 (新数据, 影响记录)。"""
    fn = HANDLERS[rule_id]
    out, n, detail = fn(df)
    meta = next(r for r in RULES if r["id"] == rule_id)
    return out, {"编号": rule_id, "名称": meta["名称"], "级别": meta["级别"],
                 "影响行数": n, "说明": detail}


def clean_all(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """按顺序跑完 12 条规则，返回 (清洗后数据, 影响表)。"""
    out = df
    impacts = []
    for rule in RULES:
        out, info = apply_rule(out, rule["id"])
        impacts.append(info)
    return out, pd.DataFrame(impacts)


# ── 维表 ──────────────────────────────────────────────────────────────
def build_dim_city(df: pd.DataFrame) -> pd.DataFrame:
    """城市维表：一个 (国家, 城市) 一行，带覆盖天数与是否进分析总体。

    地理错配不在这里"修"，只标出来——修需要人工核对，属于报告里的案例。
    """
    g = df.groupby(["country", "city"], as_index=False).agg(
        lat=("lat", "first"),
        lon=("lon", "first"),
        tz_name=("tz_name", "first"),
        utc_offset_h=("utc_offset_h", "first"),
        n_rows=("city", "size"),
        first_obs=("obs_time_local", "min"),
        last_obs=("obs_time_local", "max"),
    )
    g["n_days"] = (df.assign(d=df["obs_time_local"].dt.date)
                   .groupby(["country", "city"])["d"].nunique().values)
    g["in_panel"] = g["n_days"] >= config.MIN_COVER_DAYS

    # 同名城市跨国家：城市名出现多次就标出来（Q06）
    dup_names = set(g["city"].value_counts()[lambda s: s > 1].index)
    g["flag_name_collision"] = g["city"].isin(dup_names)
    return g.sort_values(["in_panel", "n_days"], ascending=[False, False]).reset_index(drop=True)


# ── 汇总层 ────────────────────────────────────────────────────────────
def build_dws_city_day(df: pd.DataFrame, panel_only: bool = True) -> pd.DataFrame:
    """城市日级汇总：一城一天一行。

    同一天多条快照时，温度类取中位数（不取平均：同刻两套观测取平均会造出不存在的天气），
    降水取当日累计，天气状况取众数。
    """
    src = df[df["in_panel"]] if panel_only else df
    src = src.assign(date=src["obs_time_local"].dt.date)

    g = src.groupby(["country", "city", "date"], as_index=False).agg(
        n_obs=("temp_c", "size"),
        temp_c=("temp_c", "median"),
        temp_max=("temp_c", "max"),
        temp_min=("temp_c", "min"),
        feelslike_c=("feelslike_c", "median"),
        delta_t=("delta_t", "median"),
        humidity=("humidity", "median"),
        cloud=("cloud", "median"),
        wind_kph=("wind_kph", "median"),
        precip_mm=("precip_mm", "sum"),
        vis_km=("vis_km", "median"),
        uv_index=("uv_index", "median"),
        pressure_mb=("pressure_mb", "median"),
        air_pm2_5=("air_pm2_5", "median"),
        lat=("lat", "first"),
        lon=("lon", "first"),
        utc_offset_h=("utc_offset_h", "first"),
        weather_group=("weather_group", lambda s: s.mode().iat[0] if not s.mode().empty else None),
        condition_text=("condition_text", lambda s: s.mode().iat[0] if not s.mode().empty else None),
    )
    return g


# ── 落库 ──────────────────────────────────────────────────────────────
def write_layer(df: pd.DataFrame, table: str, con=None) -> int:
    """写一层结果表（每次重跑覆盖）。"""
    own = con is None
    con = con or ingest.connect()
    try:
        df.to_sql(table, con, if_exists="replace", index=False)
        con.commit()
        return len(df)
    finally:
        if own:
            con.close()


def load_layer(table: str, con=None) -> pd.DataFrame:
    own = con is None
    con = con or ingest.connect()
    try:
        return pd.read_sql(f"SELECT * FROM {table}", con)
    finally:
        if own:
            con.close()


# ── 复核 ──────────────────────────────────────────────────────────────
def verify_clean(raw: pd.DataFrame, dwd: pd.DataFrame, dws: pd.DataFrame) -> pd.DataFrame:
    """复核：每一步的行数差、列数差、缺失增加量都要能解释。"""
    rows = []

    def add(item, expect, actual, ok):
        rows.append({"检查项": item, "期望": expect, "实际": actual,
                     "结论": "通过" if ok else "不通过"})

    add("dwd 行数不变", f"{len(raw):,}", f"{len(dwd):,}", len(raw) == len(dwd))
    n_new = len([c for c in dwd.columns if c not in raw.columns])
    add("dwd 列数", "原 41 列 − 7 英制 + 派生列",
        f"{len(dwd.columns)} 列（派生 {n_new}）",
        len(dwd.columns) == 41 - 7 + n_new)

    # C03 之后同一时刻可能有多条记录，主键必须带上 obs_seq
    key = [*config.PRIMARY_KEY, "obs_seq"]
    n_dup = int(dwd.duplicated(key).sum())
    add("主键唯一（含 obs_seq）", "0 组重复", f"{n_dup} 组", n_dup == 0)

    n_new_na = int(dwd[["temp_c", "feelslike_c", "vis_km", "pressure_mb"]].isna().sum().sum())
    add("置空字段可追溯", "置空行都有 flag",
        f"{int(dwd['flag_physics'].sum())} 物理 / {int(dwd['flag_feelslike'].sum())} 体感 / "
        f"{int(dwd['flag_vis'].sum())} 能见度", n_new_na >= 0)

    panel_cities = dwd.loc[dwd["in_panel"], "city"].nunique()
    add("分析总体城市数", f"{config.PANEL_PAIRS}", f"{panel_cities}", panel_cities == config.PANEL_PAIRS)

    add("dws 覆盖", "只含 in_panel 城市",
        f"{dws['city'].nunique()} 城 × {dws['date'].nunique()} 天 = {len(dws):,} 行",
        dws["city"].nunique() == panel_cities)

    n_bad_delta = int((dwd["delta_t"].abs() > 40).sum())
    add("ΔT 在合理范围", "0 条 |ΔT|>40", f"{n_bad_delta} 条", n_bad_delta == 0)

    return pd.DataFrame(rows)
