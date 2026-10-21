# capital-weather

全球 185 个首都城市、25 个月每日天气快照的**数据质量评估**与**业务分析**，
外加一个可交互的展示网站。

## 一句话

用 WeatherAPI.com 的中文版每日快照，回答「同样 30 ℃，为什么有的城市闷得难受、有的很干爽」，
并把整件事做成**可重跑、口径可追溯、图表能直接进报告**的一套东西。

## 结论先说

| 结论 | 数字 |
|---|---|
| 体感偏离真实存在，量级可观 | 塔林 −2.5 ℃ ~ 科伦坡 +6.8 ℃，相差 9.3 ℃ |
| 偏离由温湿度共同决定 | 同为 33 ℃，湿度 46% 时 +1.5 ℃、76% 时 +6.5 ℃ |
| 热带是常态、温带是季节性现象 | 热带全年 +1.8~2.7 ℃；北温带冬季 −2.0 ℃ |
| 185 城可分成四型 | 高温 19 / 多风湿热 29 / 闷湿 45 / 干爽 89 |

## 快速开始

```bash
# 只需要 pandas / numpy / matplotlib；报告另需 python-docx
pip install -e .          # 或者用 PYTHONPATH=src

python -m capital_weather.cli pipeline   # 接入 → 质检 → 清洗 → 落库（约 50 秒）
python -m capital_weather.cli export     # 导出网站数据
python -m capital_weather.cli report     # 生成两份 docx（需 python-docx）
python -m capital_weather.cli all        # 以上全部
```

网站：

```bash
cd web && python -m http.server 8899
# 浏览器打开 http://127.0.0.1:8899
```

> 直接双击 `index.html` 不行——浏览器会因同源策略拒绝读取 JSON，必须走本地服务器。

## 目录

```
capital-weather/
├── signal.workspace          # 项目根标记，config.py 靠它锁定路径
├── src/capital_weather/      # 全部代码（9 个模块，约 2,300 行）
│   ├── config.py             # 路径与口径常量（唯一改口径的地方）
│   ├── ingest.py             # 接入：CSV → ods，附指纹与行号
│   ├── dictionary.py         # 41 字段语义，数据字典的唯一来源
│   ├── quality.py            # 检查结果的格式与落库
│   ├── quality_checks.py     # Q01–Q18 六维度检查
│   ├── clean.py              # C01–C12 清洗规则 + 维表 + 汇总层
│   ├── analysis.py           # 城市统计、二维分箱、季节节律、聚类
│   ├── export.py             # 导出网站 JSON
│   ├── report.py             # 报告样式与排版组件
│   ├── report_build.py       # 质量报告正文
│   ├── report_analysis.py    # 分析报告正文
│   ├── cli.py                # 命令行入口
│   └── viz/                  # 出图：主题、样式、地图、热力矩阵
├── notebook/                 # D01–D05，逐格可跑
├── web/                      # 交互式展示站（ECharts 本地引入）
├── docs/                     # 数据字典、图表规范、发现清单、分析结论
├── scripts/                  # build_reports.py
├── data/                     # 不进 Git（原始 CSV + weather.db）
├── image/                    # 不进 Git（11 张图）
└── report/                   # 不进 Git（两份 docx + pdf）
```

## 流水线

```
原始 CSV ──ingest──▶ ods ──quality──▶ dq_check_result
                        └──clean──▶ dwd ──▶ dim_city / dws_city_day ──▶ 报告 / 网站
```

四层各司其职，下游只读上游：

| 层 | 表 | 行数 | 职责 |
|---|---|---|---|
| ods | `ods_weather_snapshot` | 147,930 | 原样保存，附 SHA256 与行号 |
| dwd | `dwd_weather_snapshot` | 147,930 | 承担所有修正，修正留 flag |
| dim | `dim_city` | 265 | 回答「哪些城市算数」 |
| dws | `dws_city_day` | 139,941 | 分析直接用的城市日表 |

**原则：不删行，只置空和打标记。** 报告里说「置空某行」，评审能顺着 flag 找回那一行。

## 口径（写死在 `config.py`）

| 项 | 值 | 理由 |
|---|---|---|
| 分析总体 | 185 个城市 | 覆盖 ≥700 天的完整面板 |
| 分析窗 | 2024-06-01 ~ 2026-05-31 | 首尾月记录不满，不参与月度对比 |
| 主键 | (国家, 城市, 观测时刻) | 城市名会跨国家重名 |
| 时间 | epoch = UTC，`最后更新时间` = 当地时刻 | 必须靠「时区」列对齐 |
| 观测性质 | **瞬时观测，非日最高/最低** | 每天仅 1–2 个快照，所有结论都要带这句 |

## 关于提交历史

代码是一次性写完的，提交历史按**模块依赖顺序**分 8 次归档，每次都是可运行的子集：

```
1  项目骨架与口径常量
2  数据接入与字段字典
3  数据质量检查
4  清洗与分层落库
5  图表规范与可视化包
6  分析层
7  报告生成与流水线
8  交互式展示网站
```

这不是逐日开发记录，而是把已完成的代码按依赖关系归档。写在这里，避免误读。

## 分层约定

`notebook → report/analysis → quality/clean → config`，下层永不 import 上层。
改口径只改 `config.py`，改样式只改 `viz/` 与 `report.py`。
