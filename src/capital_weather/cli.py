#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""命令行入口：一条命令跑完流水线。

用法：
    python -m capital_weather.cli pipeline    # 接入 → 质检 → 清洗 → 落库
    python -m capital_weather.cli export      # 导出网站数据
    python -m capital_weather.cli report      # 生成两份报告（需要先跑 pipeline）
    python -m capital_weather.cli all         # 以上全部

设计原则：**幂等**。重复跑结果一致，不追加、不重复。
每一步都会打印行数与断言结果，跑完写一条运行日志。
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from . import config


def _log(lines: list[str]) -> None:
    """把本次运行写进 data/pipeline_run.log（只保留最近 20 次）。"""
    p = config.DATA_DIR / "pipeline_run.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    old = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
    keep = old[-400:] if len(old) > 400 else old
    keep.append("")
    keep.extend(lines)
    p.write_text("\n".join(keep), encoding="utf-8")


def cmd_pipeline(verbose: bool = True) -> int:
    """接入 → 质检 → 清洗 → 落库。"""
    from . import clean, ingest, quality, quality_checks

    t0 = time.time()
    out: list[str] = []
    ok = True

    def say(s: str) -> None:
        if verbose:
            print(s)
        out.append(s)

    say(f"=== 流水线 {datetime.now():%Y-%m-%d %H:%M:%S} ===")

    # 1 接入
    src = ingest.ensure_raw()
    df = ingest.read_raw(src)
    info = ingest.write_ods(df, src)
    chk = ingest.verify(df, src)
    hard = chk[chk["级别"] == "硬性"]
    n_ok = int((hard["结论"] == "通过").sum())
    say(f"[1/4] 接入    {info['n_rows']:,} 行  SHA256 {info['src_sha256'][:12]}…  "
        f"断言 {n_ok}/{len(hard)}")
    if n_ok != len(hard):
        say("      接入断言未全部通过，停止")
        _log(out)
        return 1

    # 2 质检
    res = quality_checks.run_checks(df)
    quality.save_results(res)
    s = quality.summary(res)
    tot = s[s["维度"] == "合计"].iloc[0]
    say(f"[2/4] 质检    {len(res)} 项：{tot['通过']} 通过 / {tot['警告']} 警告 / "
        f"{tot['不通过']} 不通过")

    # 3 清洗
    dwd, impacts = clean.clean_all(df)
    say(f"[3/4] 清洗    {len(impacts)} 条规则，置空 "
        f"{int(impacts.loc[impacts['级别'] == '置空', '影响行数'].sum()):,} 行，"
        f"行数 {len(df):,} → {len(dwd):,}")

    # 4 落库
    dim = clean.build_dim_city(dwd)
    dws = clean.build_dws_city_day(dwd)
    n1 = clean.write_layer(dwd, clean.DWD_TABLE)
    n2 = clean.write_layer(dim, clean.DIM_TABLE)
    n3 = clean.write_layer(dws, clean.DWS_TABLE)
    say(f"[4/4] 落库    dwd {n1:,} / dim {n2:,} / dws {n3:,}")

    # 复核
    v = clean.verify_clean(df, dwd, dws)
    bad = v[v["结论"] != "通过"]
    say(f"      复核 {len(v) - len(bad)}/{len(v)} 通过"
        + ("" if bad.empty else f"，未通过：{', '.join(bad['检查项'])}"))
    if not bad.empty:
        ok = False

    say(f"=== 完成，用时 {time.time() - t0:.1f}s ===")
    _log(out)
    return 0 if ok else 1


def cmd_export() -> int:
    from . import export
    export.main()
    return 0


def cmd_report() -> int:
    """生成两份 docx。

    报告生成器放在 scripts/，用 importlib 按文件路径加载——
    这样不依赖 sys.path 里有没有 scripts，也不会和包内模块重名。
    """
    import importlib.util

    path = config.PROJECT_ROOT / "scripts" / "build_reports.py"
    if not path.exists():
        print(f"未找到 {path}，跳过报告生成")
        return 1
    spec = importlib.util.spec_from_file_location("build_reports", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except ModuleNotFoundError as e:
        if e.name == "docx":
            print("生成报告需要 python-docx：pip install python-docx")
            return 2
        raise
    return mod.main()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="capital_weather", description="全球首都天气快照流水线")
    ap.add_argument("command", choices=["pipeline", "export", "report", "all"],
                    help="pipeline=接入到落库；export=导出网站数据；report=生成报告；all=全部")
    ap.add_argument("-q", "--quiet", action="store_true", help="只输出错误")
    args = ap.parse_args(argv)

    if args.command == "pipeline":
        return cmd_pipeline(not args.quiet)
    if args.command == "export":
        return cmd_export()
    if args.command == "report":
        return cmd_report()

    rc = cmd_pipeline(not args.quiet)
    if rc != 0:
        return rc
    rc = cmd_export()
    if rc != 0:
        return rc
    return cmd_report()


if __name__ == "__main__":
    raise SystemExit(main())