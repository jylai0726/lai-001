#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""字段语义：数据字典的唯一来源。

只因为"字段的含义、单位、合法域变了"而改（AGENTS.md 第 2 条）。
notebook 里的字典表、docs/数据字典.md 都由这里生成，避免文档和代码各写一份、对不上。
"""
from __future__ import annotations

import pandas as pd

from . import config

# 字段 → (单位, 合法域, 口径备注, 已知问题)
# 备注写"这个数是怎么来的"，问题写"它哪里不可信"——两者都不写废话。
FIELD_META: dict[str, tuple[str, str, str, str]] = {
    "country": ("—", "192 个国家", "原始字段", "与城市存在错配，见 Q13"),
    "city": ("—", "256 个城市名", "原始字段", "7 个城市名跨国家重名，见 Q06"),
    "lat": ("度", "-90 ~ 90", "城市中心纬度", "个别城市与国家不匹配"),
    "lon": ("度", "-180 ~ 180", "城市中心经度", "个别城市与国家不匹配"),
    "tz_name": ("—", "200 个取值", "中文式时区名（如“亚洲/喀布尔”），非 IANA", "需映射成 IANA 才能算当地时刻"),
    "obs_epoch": ("Unix 秒", "≥ 0", "UTC 采集时刻，同批次城市共用一个值", "与 obs_time_local 差一个时区偏移"),
    "obs_time_local": ("当地时刻", "2024-05-16 ~ 2026-06-17", "当地时刻，字符串不带时区标记", "必须靠 tz_name 对齐，不能直接排序"),
    "temp_c": ("℃", "-60 ~ 60", "**瞬时观测值**，不是日最高/最低", "苏瓦出现 79.3 ℃，见 Q07"),
    "temp_f": ("℉", "—", "由 temp_c 换算，仅展示", "精度冗余，计算一律用 temp_c"),
    "condition_text": ("—", "54 类", "天气现象文本", "粒度混乱（晴天/晴朗并存），含 1 条英文"),
    "wind_mph": ("mph", "—", "仅展示", "精度冗余"),
    "wind_kph": ("km/h", "0 ~ 200", "10 米风速", "布琼布拉出现 2,963 km/h，见 Q07"),
    "wind_degree": ("度", "1 ~ 360", "风向角度，0 被写成 1 或缺测", "无真 0 值，需注意"),
    "wind_dir": ("—", "16 个方位", "中文 16 方位缩写（如“东东北”）", "需转成标准方位码"),
    "pressure_mb": ("mb", "870 ~ 1085", "海平面气压", "特古西加尔巴出现 3,006 mb，见 Q07"),
    "pressure_in": ("inHg", "—", "仅展示", "精度冗余"),
    "precip_mm": ("mm", "0 ~ 500", "观测时段内降水量，精度 0.01", "微量降水被舍成 0，见 Q17"),
    "precip_in": ("in", "—", "仅展示", "只有 76 个取值，精度损失严重"),
    "humidity": ("%", "0 ~ 100", "相对湿度", "—"),
    "cloud": ("%", "0 ~ 100", "云量", "与天气状况一致性良好"),
    "feelslike_c": ("℃", "-70 ~ 70", "体感温度，**官方未公布公式**", "核心变量，8.1% 的记录与气温差 >5 ℃，见 Q16"),
    "feelslike_f": ("℉", "—", "仅展示", "精度冗余"),
    "vis_km": ("km", "0 ~ 60", "能见度", "0 值 955 条中 941 条为雾/霾（真实），6 条为晴/多云，见 Q12"),
    "vis_miles": ("mi", "—", "仅展示", "只有 13 个取值，精度损失严重"),
    "uv_index": ("无量纲", "0 ~ 16", "紫外线指数", ">12 共 2,517 条，见 Q08"),
    "gust_mph": ("mph", "—", "仅展示", "精度冗余"),
    "gust_kph": ("km/h", "0 ~ 220", "阵风风速", "与风速同源异常"),
    "air_co": ("μg/m³", "≥ 0", "一氧化碳浓度", "—"),
    "air_o3": ("μg/m³", "≥ 0", "臭氧浓度", "—"),
    "air_no2": ("μg/m³", "≥ 0", "二氧化氮浓度", "—"),
    "air_so2": ("μg/m³", "≥ 0", "二氧化硫浓度", "—"),
    "air_pm2_5": ("μg/m³", "0 ~ 1000", "PM2.5 浓度", ">500 共 86 条"),
    "air_pm10": ("μg/m³", "0 ~ 2000", "PM10 浓度", "出现负值 -1,848，见 Q07"),
    "air_us_epa_index": ("等级", "1 ~ 6", "**等级编码，不是浓度**", "不能当连续值参与回归"),
    "air_gb_defra_index": ("等级", "1 ~ 10", "**等级编码，不是浓度**", "与 US-EPA 分级口径不同，不可混用"),
    "sunrise": ("当地时刻", "12 小时制", "日出时刻，形如 04:50 AM", "需转 24 小时制"),
    "sunset": ("当地时刻", "12 小时制", "日落时刻", "12 条日落早于日出，见 Q14"),
    "moonrise": ("当地时刻", "12 小时制", "月出时刻", "—"),
    "moonset": ("当地时刻", "12 小时制", "月落时刻", "—"),
    "moon_phase": ("—", "8 类", "月相名称", "—"),
    "moon_illumination": ("%", "0 ~ 100", "月亮照度", "整数，精度足够"),
}

# 字典表要展示的列顺序
DICT_COLUMNS = ["字段", "中文名", "类型", "单位", "合法域", "缺失数", "唯一值", "实测范围", "口径备注", "已知问题"]


def _range_of(s: pd.Series) -> str:
    """实测范围：数值给 min~max，文本给“N 类”。大数用千分位，避免科学计数法。"""
    if pd.api.types.is_numeric_dtype(s) and s.notna().any():
        lo, hi = s.min(), s.max()
        if abs(hi) >= 1e6:
            return f"{lo:,.0f} ~ {hi:,.0f}"
        return f"{lo:g} ~ {hi:g}"
    return f"{s.nunique()} 类"


def build_dictionary(df: pd.DataFrame) -> pd.DataFrame:
    """生成数据字典：字段语义 + 实测统计。

    df 是 ods 层读回来的原始数据（含 41 列）。不在字典里的列（溯源列）跳过。
    """
    rows = []
    for col in df.columns:
        if col not in FIELD_META:
            continue
        unit, domain, note, issue = FIELD_META[col]
        rows.append({
            "字段": col,
            "中文名": config.COLUMNS_REVERSE.get(col, ""),
            "类型": str(df[col].dtype),
            "单位": unit,
            "合法域": domain,
            "缺失数": int(df[col].isna().sum()),
            "唯一值": int(df[col].nunique()),
            "实测范围": _range_of(df[col]),
            "口径备注": note,
            "已知问题": issue,
        })
    return pd.DataFrame(rows, columns=DICT_COLUMNS)


def to_markdown(dic: pd.DataFrame) -> str:
    """把字典表渲染成 Markdown（不依赖 tabulate）。"""
    head = "| " + " | ".join(DICT_COLUMNS) + " |"
    sep = "| " + " | ".join("---" for _ in DICT_COLUMNS) + " |"
    body = [
        "| " + " | ".join(str(r[c]).replace("|", "\\|") for c in DICT_COLUMNS) + " |"
        for _, r in dic.iterrows()
    ]
    return "\n".join([head, sep, *body])
