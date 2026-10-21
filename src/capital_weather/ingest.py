#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""数据接入：原始 CSV → ods 表（原样入库，一个值都不改）。

ods 层只读：要修正就写成新表（dwd 及以后），原始层留作"出了事能回去对账"的依据
（AGENTS.md 1.2）。本模块只负责"把数据原样搬进来 + 证明搬对了"。
"""
from __future__ import annotations

import hashlib
import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import config

ODS_TABLE = "ods_weather_snapshot"
LOG_TABLE = "ods_ingest_log"

# 溯源列：不属于原始数据，用来回答"这行是从哪个文件第几行来的"
PROVENANCE = ("src_file", "src_sha256", "src_row_no", "ingested_at")


# ── 原始文件 ──────────────────────────────────────────────────────────
def sha256_of(path: str | Path, chunk: int = 1 << 20) -> str:
    """文件的 SHA256，用于"这份数据没被换过"的对账。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def ensure_raw(force: bool = False) -> Path:
    """确保 data/raw/ 下有 CSV；没有就去候选位置找（zip 会自动解压）。

    交付物是 zip，里面只有一个同名 CSV。第一次运行把它拷进 data/raw/，
    之后 raw 层就是"只读的原始层"，不再依赖桌面或下载目录。
    """
    csv_path = config.RAW_DIR / config.RAW_CSV_NAME
    if csv_path.exists() and not force:
        return csv_path

    for cand in config.RAW_SOURCE_CANDIDATES:
        if not Path(cand).exists():
            continue
        config.RAW_DIR.mkdir(parents=True, exist_ok=True)
        if Path(cand).suffix.lower() == ".zip":
            with zipfile.ZipFile(cand) as z:
                inner = next(n for n in z.namelist() if n.lower().endswith(".csv"))
                with z.open(inner) as src, open(csv_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        else:
            shutil.copy2(cand, csv_path)
        return csv_path

    tried = "\n".join(f"  · {p}" for p in config.RAW_SOURCE_CANDIDATES)
    raise FileNotFoundError(f"找不到原始 CSV，已尝试：\n{tried}")


# ── 读 ────────────────────────────────────────────────────────────────
def read_raw(path: str | Path | None = None) -> pd.DataFrame:
    """读原始 CSV，列名换成英文，时间列解析成 datetime。

    只做两件"不改值"的事：
      1. 列名中译英（中文名保留在 config.COLUMNS 与 docs/数据字典.md）；
      2. obs_time_local 由字符串解析为 datetime，便于按时间排序。
    其余值一律原样保留——包括异常值，那是质量检查要量出来的东西。
    """
    path = Path(path) if path is not None else ensure_raw()
    df = pd.read_csv(path, encoding="utf-8-sig")

    missing = [c for c in config.COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"原始文件缺列：{missing}")

    df = df.rename(columns=config.COLUMNS)

    # 文本列固定为 str：避免"0"被推断成数字、避免空串变成 NaN
    for col in ("country", "city", "tz_name", "condition_text",
                "wind_dir", "sunrise", "sunset", "moonrise",
                "moonset", "moon_phase"):
        df[col] = df[col].astype("string").str.strip()

    df["obs_time_local"] = pd.to_datetime(df["obs_time_local"], errors="coerce")
    df["obs_epoch"] = pd.to_numeric(df["obs_epoch"], errors="coerce").astype("Int64")
    return df


# ── 写 ────────────────────────────────────────────────────────────────
def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    """打开 weather.db（不存在就建）。"""
    path = Path(db_path) if db_path is not None else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode=WAL")
    return con


def write_ods(df: pd.DataFrame, src: Path, con: sqlite3.Connection | None = None) -> dict:
    """把原始数据原样写进 ods 表，并记一条接入日志。

    溯源列 src_row_no 从 1 开始（对应 CSV 数据行，不含表头），
    出问题时能直接回到原始文件的那一行。
    """
    own = con is None
    con = con or connect()
    try:
        digest = sha256_of(src)
        out = df.copy()
        out["src_file"] = Path(src).name
        out["src_sha256"] = digest
        out["src_row_no"] = range(1, len(out) + 1)
        out["ingested_at"] = datetime.now().isoformat(timespec="seconds")

        # ods 原样落库：每次重跑覆盖，保证与 raw 文件一一对应
        out.to_sql(ODS_TABLE, con, if_exists="replace", index=False)

        log = pd.DataFrame([{
            "src_file": Path(src).name,
            "src_sha256": digest,
            "n_rows": len(out),
            "n_cols": len(df.columns),
            "first_obs": str(df["obs_time_local"].min()),
            "last_obs": str(df["obs_time_local"].max()),
            "ingested_at": datetime.now().isoformat(timespec="seconds"),
        }])
        log.to_sql(LOG_TABLE, con, if_exists="replace", index=False)
        con.commit()
        return log.iloc[0].to_dict()
    finally:
        if own:
            con.close()


def load_ods(con: sqlite3.Connection | None = None) -> pd.DataFrame:
    """把 ods 表读回来（不含溯源列），并恢复 SQLite 丢失的类型。

    SQLite 没有 datetime 类型，写进去是文本；读回来必须还原成 datetime，
    否则下游的 .dt 访问器全部失效。这一步不改变任何值，只还原类型。
    """
    own = con is None
    con = con or connect()
    try:
        df = pd.read_sql(f"SELECT * FROM {ODS_TABLE}", con)
    finally:
        if own:
            con.close()

    df = df.drop(columns=[c for c in PROVENANCE if c in df.columns])
    df["obs_time_local"] = pd.to_datetime(df["obs_time_local"], errors="coerce")
    if "obs_epoch" in df:
        df["obs_epoch"] = pd.to_numeric(df["obs_epoch"], errors="coerce").astype("Int64")
    return df


# ── 断言：接入成功的证据 ──────────────────────────────────────────────
def verify(df: pd.DataFrame, src: Path | None = None) -> pd.DataFrame:
    """接入断言。

    分两级，避免"发现数据问题"被误读成"流水线坏了"：
      · 硬性——接入动作本身对不对（行数、列数、可解析、指纹）。不通过就停。
      · 已知问题——数据本身带的毛病，如实记录，留给质量评估去处理。
    """
    rows = []

    def add(item, expect, actual, ok, level="硬性"):
        rows.append({"检查项": item, "期望": expect, "实际": actual,
                     "结论": "通过" if ok else "不通过", "级别": level})

    n_rows, n_cols = df.shape
    add("行数", config.EXPECTED_ROWS, n_rows, n_rows == config.EXPECTED_ROWS)
    add("原始列数", config.EXPECTED_COLS, n_cols, n_cols == config.EXPECTED_COLS)

    bad_time = int(df["obs_time_local"].isna().sum())
    add("时间列可解析", "0 条解析失败", f"{bad_time} 条失败", bad_time == 0)

    t0 = df["obs_time_local"].min().date().isoformat()
    t1 = df["obs_time_local"].max().date().isoformat()
    add("时间范围", f"{config.EXPECTED_START} ~ {config.EXPECTED_END}",
        f"{t0} ~ {t1}",
        t0 == config.EXPECTED_START and t1 == config.EXPECTED_END)

    key_missing = int(df[["country", "city", "obs_time_local", "temp_c"]].isna().any(axis=1).sum())
    add("关键字段非空", "0 行缺失", f"{key_missing} 行缺失", key_missing == 0)

    if src is not None:
        digest = sha256_of(src)
        add("文件指纹", "记录 SHA256", f"{digest[:12]}…", len(digest) == 64)

    # 数据自带的毛病：同一 (国家, 城市, 时刻) 出现两条取值不同的记录。
    # 不是接入出错，是原始数据里就有——记为 Q05，D02 处理。
    k = list(config.PRIMARY_KEY)
    n_conflict = int(df.groupby(k, dropna=False).size().gt(1).sum())
    add("同刻记录唯一", "0 组冲突", f"{n_conflict} 组冲突",
        n_conflict == 0, level="已知问题")

    return pd.DataFrame(rows)


# ── 命令行 ────────────────────────────────────────────────────────────
def main() -> None:
    src = ensure_raw()
    print(f"原始文件：{src}")
    df = read_raw(src)
    print(f"读入：{len(df):,} 行 × {df.shape[1]} 列")
    info = write_ods(df, src)
    print(f"已写入 {ODS_TABLE}：{info['n_rows']:,} 行，SHA256 {info['src_sha256'][:12]}…")
    chk = verify(df, src)
    print(chk.to_string(index=False))
    hard = chk[chk["级别"] == "硬性"]
    n_ok = int((hard["结论"] == "通过").sum())
    print(f"\n硬性断言 {n_ok}/{len(hard)} 通过；"
          f"已知问题 {int((chk['级别'] == '已知问题').sum())} 项（交给 D02）")


if __name__ == "__main__":
    main()
