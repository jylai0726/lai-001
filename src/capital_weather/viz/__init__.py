#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @File       : __init__.py.py
# @Path       : signal-insight/src/signal_insight/viz/__init__.py.py
# @Project    : signal-insight
# @Author     : Matri
# @Date       : 2026-10-14 08:31:17
# @Version    : v1.0.0
# @Description: 
# @ChangeLog:
#   2026-10-14 08:31:17 | Matri | v1.0.0 | 初始化创建
"""图表：theme 管主题（语义色、切换主题、标题区），maps 管地图，heatmatrix 管热力矩阵，styles/ 放主题文件。

D02 时这里是 viz.py + theme.py 两个文件；D04 主题改用 .mplstyle 文件，
数据文件只能跟着"包"一起安装，于是 viz 变成了文件夹。下面这行"重新导出"保证原来的写法一行都不用改：
    from signal_insight import viz;  viz.finish(...)、viz.apply_theme("business")   照样能用
    from signal_insight.viz import MAIN, GRAY                                       照样能用
"""
from .theme import *          # noqa: F401,F403  （theme.py 的 __all__ 决定导出哪些名字）
from .theme import __all__ as _theme_all
from . import maps            # noqa: F401  地图用 viz.maps.xxx 调用
from .heatmatrix import matrix, MatrixPlot   # noqa: F401  热力矩阵：viz.matrix(...)

__all__ = [*_theme_all, "maps", "matrix", "MatrixPlot"]

# D02 主题引擎里的这些名字 D04 删掉了。直接报 AttributeError 看不出原因，这里给一句迁移提示。
_REMOVED = {
    "Theme": "主题现在是 styles/ 里的 .mplstyle 文件，没有 Theme 类了",
    "get_theme": "用 viz.available_themes() 查看有哪些主题",
    "register_theme": "新主题 = 写一个 .mplstyle 文件，用 viz.apply_theme(文件路径) 加载",
    "current_theme": "当前外观就是 plt.rcParams；语义色是固定常量",
}


# 后来才加进 theme.py 的名字。报"没有这个属性"时，八成不是代码问题，是内核里还挂着旧模块：
# Python 只在第一次 import 时执行模块代码，之后改文件、重跑单元格都不会重新加载。
_NEWER = {
    "grid": "后来新增的（按图类型显式开网格）",
    "EDGE": "后来新增的（底轴线与分割线颜色）",
}


def __getattr__(name):
    if name in _REMOVED:
        raise AttributeError(f"viz.{name} 已在 D04 移除：{_REMOVED[name]}")
    if name in _NEWER:
        raise AttributeError(
            f"viz.{name} 是{_NEWER[name]}，但当前内核里还是旧版模块。\n"
            "这不是代码问题：Python 只在第一次 import 时加载模块，改完文件重跑单元格不会重新加载。\n"
            "解决：菜单 Kernel → Restart & Run All（或 Restart 后从第一格重跑）。"
        )
    raise AttributeError(f"module 'capital_weather.viz' has no attribute {name!r}")


if __name__ == '__main__':
    pass
