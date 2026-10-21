#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""稽核记录的格式：一条检查结果长什么样、怎么落库、怎么汇总。

只因为"稽核记录、数据画像的格式变了"而改（AGENTS.md 第 2 条）。
具体的检查项不在这里，在 quality_checks.py——那边只管"查什么"，这边只管"怎么记"。
"""
from __future__ import annotations

import sqlite3

import pandas as pd

STATUSES = ("通过", "警告", "不通过")
DIMENSIONS = ("完整性", "唯一性", "有效性", "一致性", "准确性", "时效性")

# 一条检查结果的 8 个字段，顺序固定
COLUMNS = ["check_id", "维度", "检查项", "表字段", "结果", "状态", "证据", "处理决定"]

RESULT_TABLE = "dq_check_result"


def profile(df: pd.DataFrame) -> pd.DataFrame:
    """数据画像：每个字段一行。

    缺失值包括 NaN/None/NA，以及文本类字段去掉首尾空白后为空的字符串；
    唯一值和示例值都基于非缺失值算，保证各统计项口径一致。
    """
    n = len(df)
    rows = []
    for col, s in df.items():
        missing = s.isna()
        if (pd.api.types.is_string_dtype(s) or s.dtype == object
                or isinstance(s.dtype, pd.CategoricalDtype)):
            blank = s.astype("string").str.strip().eq("").fillna(False).astype(bool)
            missing = missing | blank
        valid = s[~missing]
        try:
            n_unique = int(valid.nunique())
        except TypeError:            # 列里有 list/dict 等不可哈希的值
            n_unique = int(valid.astype(str).nunique())
        n_missing = int(missing.sum())
        rows.append({
            "字段": col,
            "类型": str(s.dtype),
            "缺失数": n_missing,
            "缺失率": n_missing / n if n else 0.0,
            "唯一值个数": n_unique,
            "示例值": valid.iloc[0] if len(valid) else None,
        })
    return pd.DataFrame(rows)


def make_record(check_id: str, dimension: str, item: str, field: str,
                result: str, status: str, evidence: str = "",
                decision: str = "") -> dict:
    """组装一条检查结果，顺便校验状态和维度没有写错。"""
    if status not in STATUSES:
        raise ValueError(f"状态只能是 {' / '.join(STATUSES)}，收到：{status}")
    if dimension not in DIMENSIONS:
        raise ValueError(f"维度只能是 {' / '.join(DIMENSIONS)}，收到：{dimension}")
    return dict(zip(COLUMNS, [check_id, dimension, item, field,
                              result, status, evidence, decision]))


def save_results(res: pd.DataFrame, con: sqlite3.Connection | None = None,
                 table: str = RESULT_TABLE) -> int:
    """把整张检查结果表落库（每次重跑覆盖，保证与当前数据一致）。"""
    from .ingest import connect          # 延迟导入：quality 不依赖 ingest 的其它功能

    own = con is None
    con = con or connect()
    try:
        out = res[COLUMNS].copy()
        out.to_sql(table, con, if_exists="replace", index=False)
        con.commit()
        return len(out)
    finally:
        if own:
            con.close()


def summary(res: pd.DataFrame) -> pd.DataFrame:
    """按维度汇总：每维度几条、通过几条、最差状态是什么。"""
    rank = {s: i for i, s in enumerate(STATUSES)}      # 通过 < 警告 < 不通过
    rows = []
    for dim in DIMENSIONS:
        part = res[res["维度"] == dim]
        if part.empty:
            continue
        worst = max(part["状态"], key=lambda s: rank[s])
        rows.append({
            "维度": dim,
            "检查项数": len(part),
            "通过": int((part["状态"] == "通过").sum()),
            "警告": int((part["状态"] == "警告").sum()),
            "不通过": int((part["状态"] == "不通过").sum()),
            "最差状态": worst,
        })
    total = {
        "维度": "合计",
        "检查项数": len(res),
        "通过": int((res["状态"] == "通过").sum()),
        "警告": int((res["状态"] == "警告").sum()),
        "不通过": int((res["状态"] == "不通过").sum()),
        "最差状态": max(res["状态"], key=lambda s: rank[s]),
    }
    return pd.DataFrame([*rows, total])


def overall_status(res: pd.DataFrame) -> str:
    """整份数据的结论：有一条不通过就是不通过，否则看警告。"""
    if (res["状态"] == "不通过").any():
        return "不通过"
    if (res["状态"] == "警告").any():
        return "警告"
    return "通过"
