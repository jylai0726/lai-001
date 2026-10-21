#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""口径常量与路径。

只会因为"文件放的位置变了、口径常量变了"而改（AGENTS.md 第 2 条）。
本模块不 import 项目里的任何模块，是最底层（AGENTS.md 3.2）。
"""
from __future__ import annotations

import os
from pathlib import Path

# ── 项目根 ────────────────────────────────────────────────────────────
# 根目录里只要有这个标记文件，就能锁定项目根，不依赖 config.py 在第几层。
WORKSPACE_MARKER = "signal.workspace"


def find_project_root(marker: str = WORKSPACE_MARKER) -> Path:
    """从本文件所在目录逐级向上找含 marker 的目录，作为项目根。"""
    for parent in Path(__file__).resolve().parents:
        if (parent / marker).exists():
            return parent
    raise FileNotFoundError(
        f"未找到项目根标记文件 {marker!r}，请确认它存在于项目根目录"
    )


PROJECT_ROOT = find_project_root()

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "weather.db"
IMAGE_DIR = PROJECT_ROOT / "image"
DOCS_DIR = PROJECT_ROOT / "docs"
REPORT_DIR = PROJECT_ROOT / "report"
NOTEBOOK_DIR = PROJECT_ROOT / "notebook"

# ── 原始数据 ──────────────────────────────────────────────────────────
# 交付的是 zip，里面只有一个 CSV；两者同名。
RAW_CSV_NAME = "全球各首都城市每日天气数据_中文.csv"
RAW_ZIP_NAME = "全球各首都城市每日天气数据_中文.zip"

# data/raw/ 里没有时，去这些位置找（第一个存在的就用），找到后拷进 data/raw/。
RAW_SOURCE_CANDIDATES = (
    RAW_DIR / RAW_CSV_NAME,
    Path.home() / "Downloads" / RAW_CSV_NAME,
    Path.home() / "Desktop" / RAW_CSV_NAME,
    Path.home() / "Downloads" / RAW_ZIP_NAME,
    Path.home() / "Desktop" / RAW_ZIP_NAME,
)

# ── 接入断言（跑通才算接入成功）────────────────────────────────────────
EXPECTED_ROWS = 147_930          # 实测行数
EXPECTED_COLS = 41               # 实测列数
EXPECTED_START = "2024-05-16"    # 最早观测时刻（当地）
EXPECTED_END = "2026-06-17"      # 最晚观测时刻（当地）

# ── 分析口径 ──────────────────────────────────────────────────────────
# 首尾月记录不满（2024-05 只有半个月、2026-06 只有半个月），月度对比不纳入。
ANALYSIS_START = "2024-06-01"
ANALYSIS_END = "2026-05-31"

MIN_COVER_DAYS = 700             # 覆盖 >= 700 天算"完整面板"
TOTAL_PAIRS = 265                # (国家, 城市) 组合数
PANEL_PAIRS = 185                # 完整面板城市数（分析总体）

# 业务1 的核心指标：体感温度与气温的偏离
DELTA_T_FLAG = 5.0               # |ΔT| > 5 ℃ 进入复核
DELTA_T_DROP = 15.0              # |ΔT| > 15 ℃ 判为不可信
# 官方体感温度与复算 Apparent Temperature 的容差：超出即判官方值不可信（C11）
FEELSLIKE_GAP = 8.0

# ── 物理边界（有效性检查用；超出即置 NaN）──────────────────────────────
# 缺失值哨兵：接口用 -9999 表示"没测到"，不是真实数值
SENTINEL_VALUE = -9999

PHYS_BOUNDS = {
    "temp_c": (-60.0, 60.0),
    "feelslike_c": (-70.0, 70.0),
    "wind_kph": (0.0, 200.0),
    "gust_kph": (0.0, 220.0),
    "pressure_mb": (870.0, 1085.0),
    "humidity": (0.0, 100.0),
    "cloud": (0.0, 100.0),
    "uv_index": (0.0, 16.0),
    "vis_km": (0.0, 60.0),
    "precip_mm": (0.0, 500.0),
    "air_pm2_5": (0.0, 1000.0),
    "air_pm10": (0.0, 2000.0),
    "moon_illumination": (0.0, 100.0),
}

# ── 列名：中文 → 英文 ─────────────────────────────────────────────────
# 变量名用英文、小写加下划线；中文名保留在 docs/数据字典.md（AGENTS.md 6.1）。
COLUMNS = {
    "国家": "country",
    "城市名称": "city",
    "纬度": "lat",
    "经度": "lon",
    "时区": "tz_name",
    "最后更新时间戳": "obs_epoch",
    "最后更新时间": "obs_time_local",
    "温度_摄氏度": "temp_c",
    "温度_华氏度": "temp_f",
    "天气状况": "condition_text",
    "风速_英里每小时": "wind_mph",
    "风速_公里每小时": "wind_kph",
    "风向角度": "wind_degree",
    "风向": "wind_dir",
    "气压_毫巴": "pressure_mb",
    "气压_英寸汞柱": "pressure_in",
    "降水量_毫米": "precip_mm",
    "降水量_英寸": "precip_in",
    "湿度": "humidity",
    "云量": "cloud",
    "体感温度_摄氏度": "feelslike_c",
    "体感温度_华氏度": "feelslike_f",
    "能见度_公里": "vis_km",
    "能见度_英里": "vis_miles",
    "紫外线指数": "uv_index",
    "阵风_英里每小时": "gust_mph",
    "阵风_公里每小时": "gust_kph",
    "空气质量_一氧化碳": "air_co",
    "空气质量_臭氧": "air_o3",
    "空气质量_二氧化氮": "air_no2",
    "空气质量_二氧化硫": "air_so2",
    "空气质量_PM2.5": "air_pm2_5",
    "空气质量_PM10": "air_pm10",
    "空气质量_US-EPA指数": "air_us_epa_index",
    "空气质量_GB-DEFRA指数": "air_gb_defra_index",
    "日出时间": "sunrise",
    "日落时间": "sunset",
    "月出时间": "moonrise",
    "月落时间": "moonset",
    "月相": "moon_phase",
    "月亮照度": "moon_illumination",
}

COLUMNS_REVERSE = {v: k for k, v in COLUMNS.items()}

# 英制列：只做展示，不参与计算（精度损失，见 Q10）
IMPERIAL_COLUMNS = (
    "temp_f", "feelslike_f", "wind_mph", "gust_mph",
    "pressure_in", "precip_in", "vis_miles",
)

# 业务主键：(国家, 城市, 观测时刻)
PRIMARY_KEY = ("country", "city", "obs_time_local")

# ── 出图与文案 ────────────────────────────────────────────────────────
THEME = os.environ.get("CAPITAL_WEATHER_THEME", "default")
AUTHOR = "capital-weather"
SOURCE_NOTE = "数据来源：WeatherAPI.com每日快照　制图：来陪可莉炸鱼组"
