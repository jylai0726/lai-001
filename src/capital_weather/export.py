#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""导出网站用的数据：从 weather.db 与 analysis 现算，产出 web/data/site.json。

只因为"网站要展示什么"而改（AGENTS.md 第 2 条）。
网站不手写任何数字——页面上每个值都能在这里找到来源。
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import analysis as an
from . import config

OUT = config.PROJECT_ROOT / "web" / "data" / "site.json"


def _db() -> pd.DataFrame:
    con = sqlite3.connect(config.DB_PATH)
    try:
        return pd.read_sql("SELECT * FROM dws_city_day", con)
    finally:
        con.close()


def build() -> dict:
    """组装网站数据。所有聚合都在这里完成，前端只负责画。"""
    df = an.load_panel()
    stats = an.city_stats(df)
    typed = an.cluster_cities(stats)
    prof = an.cluster_profile(typed)
    h = an.headline_numbers(stats)

    # ── 城市清单（前端筛选与详情用）────────────────────────────────
    cities = []
    for _, r in typed.iterrows():
        if pd.isna(r["cluster_name"]):
            continue
        cities.append({
            "city": r["city"],
            "country": r["country"],
            "type": r["cluster_name"],
            "dt": round(float(r["dt_med"]), 2),
            "dtAt": round(float(r["dt_at_med"]), 2),
            "spread": round(float(r["dt_range"]), 2),
            "temp": round(float(r["temp_mean"]), 1),
            "humidity": round(float(r["humidity_mean"]), 0),
            "wind": round(float(r["wind_mean"]), 1),
            "shareGt5": round(float(r["share_gt5"]) * 100, 1),
            "lat": round(float(r["lat"]), 2),
            "lon": round(float(r["lon"]), 2),
            "band": r["band"],
            "days": int(r["n_days"]),
        })
    cities.sort(key=lambda c: -c["dt"])

    # ── 温度 × 湿度 矩阵 ──────────────────────────────────────────
    mat, cnt = an.grid_2d(df)
    heat = []
    for i, tb in enumerate(mat.index):
        for j, hb in enumerate(mat.columns):
            v = mat.values[i, j]
            if pd.isna(v):
                continue
            heat.append([
                round(float((hb.left + hb.right) / 2), 0),      # x: 湿度
                round(float((tb.left + tb.right) / 2), 0),      # y: 气温
                round(float(v), 1),
                int(cnt.values[i, j]),
            ])

    # ── 月度节律 ──────────────────────────────────────────────────
    monthly = an.monthly_by_band(df)
    months = list(monthly.index)
    bands = {}
    for b in ("热带", "北温带", "南温带"):
        if b in monthly.columns:
            bands[b] = [None if pd.isna(v) else round(float(v), 2)
                        for v in monthly[b].tolist()]

    # ── 类型画像 ──────────────────────────────────────────────────
    types = []
    for _, r in prof.iterrows():
        types.append({
            "name": r["类型"],
            "count": int(r["城市数"]),
            "dt": round(float(r["中位 ΔT"]), 2),
            "humidity": round(float(r["湿度"]), 0),
            "wind": round(float(r["风速"]), 1),
            "temp": round(float(r["年均温"]), 1),
            "reps": r["代表城市"],
        })

    # ── 质量检查结果 ──────────────────────────────────────────────
    con = sqlite3.connect(config.DB_PATH)
    try:
        chk = pd.read_sql(
            "SELECT check_id, 维度, 检查项, 结果, 状态, 证据, 处理决定 "
            "FROM dq_check_result ORDER BY check_id", con)
        counts = pd.read_sql(
            "SELECT 状态, COUNT(*) n FROM dq_check_result GROUP BY 状态", con)
    finally:
        con.close()

    checks = [{
        "id": r["check_id"], "dim": r["维度"], "item": r["检查项"],
        "result": r["结果"], "status": r["状态"],
        "evidence": r["证据"], "decision": r["处理决定"],
    } for _, r in chk.iterrows()]

    status_count = {r["状态"]: int(r["n"]) for _, r in counts.iterrows()}

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "source": "WeatherAPI.com 每日快照（中文翻译版）",
        "window": f"{config.ANALYSIS_START} ~ {config.ANALYSIS_END}",
        "headline": {
            "cities": h["n_city"],
            "records": int(len(df)),
            "days": int(df["obs_time_local"].dt.date.nunique()),
            "dtMax": round(h["dt_max"], 1),
            "dtMaxCity": h["dt_max_city"],
            "dtMin": round(h["dt_min"], 1),
            "dtMinCity": h["dt_min_city"],
            "hot": h["n_hot"],
            "hotShare": round(h["share_hot"] * 100, 0),
            "dtMedian": round(h["dt_median"], 1),
            "types": len(prof),
        },
        "cities": cities,
        "types": types,
        "heat": heat,
        "months": months,
        "bands": bands,
        "checks": checks,
        "statusCount": status_count,
        "order": list(config.__dict__.get("TYPE_ORDER", [])) or None,
    }


def main() -> None:
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

    # 两种格式，同一个数据：
    #   site.json       —— 给本地服务器用（fetch）
    #   site.inline.js  —— 数据内嵌成 JS 变量，双击 index.html 也能用。
    #                      file:// 下 fetch 被同源策略拦截，但 <script> 不受限制。
    OUT.write_text(payload, encoding="utf-8")
    inline = OUT.parent / "site.inline.js"
    inline.write_text(f"window.__SITE_DATA__={payload};", encoding="utf-8")

    print(f"已导出 {OUT.name}（{OUT.stat().st_size / 1024:.0f} KB）"
          f" 与 {inline.name}（{inline.stat().st_size / 1024:.0f} KB）")
    print(f"  城市 {len(data['cities'])} · 热力格 {len(data['heat'])} "
          f"· 检查项 {len(data['checks'])}")
    print("  双击打开用 inline.js；本地服务器两种都能用")


if __name__ == "__main__":
    main()