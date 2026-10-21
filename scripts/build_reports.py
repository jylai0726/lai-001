# -*- coding: utf-8 -*-
"""生成两份报告（docx）。

报告是"产物"不是"代码"：正文在 src/capital_weather/report_build.py（质量）
与 report_analysis.py（分析），样式在 report.py。
之所以放在 scripts/ 而不是包里：它只在交付时跑一次，不是流水线的一部分。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from capital_weather import report_analysis, report_build  # noqa: E402


def main() -> int:
    report_build.build_quality()
    report_analysis.build()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
