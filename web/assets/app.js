/* ============================================================
   全球首都体感温度图谱 · 交互逻辑
   数据来自 data/site.json（由 src/capital_weather/export.py 导出）
   图表引擎：ECharts 5.5.1（本地引入，无需联网）
   ============================================================ */
(function () {
  "use strict";

  var TYPE_COLOR = {
    "高温型": "#1D6FA5",
    "多风湿热型": "#7A5EA8",
    "闷湿型": "#D9822B",
    "干爽型": "#8E99A6"
  };
  var TYPE_ORDER = ["高温型", "多风湿热型", "闷湿型", "干爽型"];
  var BAND_COLOR = { "热带": "#D9822B", "北温带": "#1D6FA5", "南温带": "#0D7680" };
  var INK = "#2B1A18", MUTED = "#6B7280", LINE = "#E8E0DC";

  var DATA = null;
  var state = { types: new Set(TYPE_ORDER), q: "", sort: "dt-desc", status: new Set(["通过", "警告", "不通过"]) };
  var charts = {};

  /* ---------- 工具 ---------- */
  function $(id) { return document.getElementById(id); }
  function fmt(n, d) {
    if (n === null || n === undefined || isNaN(n)) return "—";
    return Number(n).toFixed(d === undefined ? 1 : d);
  }
  function sign(n, d) {
    var v = Number(n).toFixed(d === undefined ? 1 : d);
    return (n > 0 ? "+" : "") + v;
  }
  function typeTag(t) {
    return '<span class="tag" style="background:' + (TYPE_COLOR[t] || "#999") + '">' + t + "</span>";
  }

  /* ---------- 概览数字 ---------- */
  function renderHeadline() {
    var h = DATA.headline;
    $("stat-cities").textContent = h.cities;
    $("stat-max").textContent = sign(h.dtMax) + " ℃";
    $("stat-max-city").textContent = h.dtMaxCity;
    $("stat-spread").textContent = fmt(h.dtMax - h.dtMin) + " ℃";
    $("stat-types").textContent = h.types;

    $("meta-time").textContent = DATA.generated_at;
    $("meta-window").textContent = DATA.window;
    $("meta-cities").textContent = h.cities + " 城";
    $("meta-records").textContent = h.records.toLocaleString() + " 条";
  }

  /* ---------- 筛选条 ---------- */
  function renderTypeFilters() {
    var box = $("type-filters");
    box.innerHTML = "";
    var all = document.createElement("button");
    all.className = "chip on";
    all.textContent = "全部（" + DATA.cities.length + "）";
    all.onclick = function () {
      state.types = new Set(TYPE_ORDER);
      syncChips();
      renderCities();
    };
    box.appendChild(all);

    DATA.types.forEach(function (t) {
      var b = document.createElement("button");
      b.className = "chip on";
      b.dataset.type = t.name;
      b.innerHTML = '<i class="swatch" style="background:' + TYPE_COLOR[t.name] + '"></i>' +
                    t.name + "（" + t.count + "）";
      b.onclick = function () {
        if (state.types.has(t.name)) state.types.delete(t.name);
        else state.types.add(t.name);
        if (state.types.size === 0) state.types = new Set(TYPE_ORDER);
        syncChips();
        renderCities();
      };
      box.appendChild(b);
    });
  }

  function syncChips() {
    var chips = $("type-filters").querySelectorAll(".chip");
    chips.forEach(function (c, i) {
      if (i === 0) {
        c.classList.toggle("on", state.types.size === TYPE_ORDER.length);
        return;
      }
      c.classList.toggle("on", state.types.has(c.dataset.type));
    });
  }

  /* ---------- 城市表 ---------- */
  function filteredCities() {
    var q = state.q.trim().toLowerCase();
    var list = DATA.cities.filter(function (c) {
      if (!state.types.has(c.type)) return false;
      if (!q) return true;
      return c.city.toLowerCase().indexOf(q) >= 0 ||
             c.country.toLowerCase().indexOf(q) >= 0;
    });
    var s = state.sort;
    list.sort(function (a, b) {
      if (s === "dt-desc") return b.dt - a.dt;
      if (s === "dt-asc") return a.dt - b.dt;
      if (s === "humidity-desc") return b.humidity - a.humidity;
      if (s === "wind-desc") return b.wind - a.wind;
      return 0;
    });
    return list;
  }

  function renderCities() {
    var list = filteredCities();
    var body = $("city-body");
    var rows = list.map(function (c, i) {
      return '<tr data-i="' + i + '">' +
        '<td><span class="cty">' + c.city + '</span>' +
        '<span class="ctry">' + c.country + "</span></td>" +
        "<td>" + typeTag(c.type) + "</td>" +
        '<td class="num">' + sign(c.dt) + "</td>" +
        '<td class="num">' + fmt(c.humidity, 0) + "%</td>" +
        '<td class="num">' + fmt(c.wind) + "</td>" +
        "</tr>";
    }).join("");
    body.innerHTML = rows || '<tr><td colspan="5" style="padding:28px;text-align:center;color:#888">没有匹配的城市</td></tr>';
    $("table-note").textContent = "显示 " + list.length + " / " + DATA.cities.length + " 个城市";

    body.querySelectorAll("tr[data-i]").forEach(function (tr) {
      tr.onclick = function () {
        body.querySelectorAll("tr").forEach(function (x) { x.classList.remove("sel"); });
        tr.classList.add("sel");
        showDetail(list[+tr.dataset.i]);
      };
    });
  }

  /* ---------- 城市详情 ---------- */
  function showDetail(c) {
    var verdict = c.dt >= 4
      ? "体感明显高于气温，属于" + c.type + "。在这样的城市，30 ℃ 的预报体感可能接近 36 ℃。"
      : c.dt >= 1
        ? "体感略高于气温，闷热感中等。"
        : "体感等于或低于气温——干燥或风大，汗液蒸发快，体感比气温更凉。";

    $("detail").innerHTML =
      "<h3>" + c.city + "</h3>" +
      '<div class="country">' + c.country + "　·　" + c.band + "</div>" +
      typeTag(c.type) +
      '<div class="big" style="margin-top:14px">' + sign(c.dt) +
        "<small>℃ 偏离</small></div>" +
      '<div class="rows">' +
        row("官方体感 − 气温", sign(c.dt) + " ℃") +
        row("复算 AT − 气温", sign(c.dtAt) + " ℃") +
        row("偏离离散度 P90−P10", fmt(c.spread) + " ℃") +
        row("年均气温", fmt(c.temp) + " ℃") +
        row("平均湿度", fmt(c.humidity, 0) + " %") +
        row("平均风速", fmt(c.wind) + " km/h") +
        row("|ΔT| > 5 ℃ 的天数占比", fmt(c.shareGt5) + " %") +
        row("有效天数", c.days + " 天") +
      "</div>" +
      '<div class="verdict">' + verdict + "</div>";

    function row(k, v) {
      return '<div class="row"><span>' + k + "</span><b>" + v + "</b></div>";
    }
  }

  /* ---------- 图 1：排行 ---------- */
  function chartRank() {
    var picks = [];
    TYPE_ORDER.forEach(function (t) {
      DATA.cities.filter(function (c) { return c.type === t; })
        .sort(function (a, b) { return b.dt - a.dt; })
        .slice(0, 5)
        .forEach(function (c) { picks.push(c); });
    });
    picks.reverse();

    var names = picks.map(function (c) { return c.city; });
    var official = picks.map(function (c) {
      return { value: c.dt, itemStyle: { color: TYPE_COLOR[c.type] } };
    });
    var computed = picks.map(function (c) { return c.dtAt; });

    charts.rank = echarts.init($("chart-rank"));
    charts.rank.setOption({
      // right 留够：最长柱（科伦坡 6.8）要停在轴内，不能顶到卡片边缘
      grid: { left: 84, right: 58, top: 16, bottom: 34 },
      tooltip: {
        trigger: "axis", axisPointer: { type: "shadow" },
        formatter: function (ps) {
          var i = ps[0].dataIndex, c = picks[i];
          return "<b>" + c.city + "</b>（" + c.type + "）<br/>" +
                 "官方体感：" + sign(c.dt) + " ℃<br/>" +
                 "复算值：" + sign(c.dtAt) + " ℃";
        }
      },
      legend: { data: ["官方体感", "复算 AT"], right: 10, top: 0, itemWidth: 10, itemHeight: 10,
                textStyle: { color: MUTED, fontSize: 11 } },
      xAxis: {
        type: "value", name: "ΔT（℃）", nameTextStyle: { color: MUTED, fontSize: 11 },
        // 最大值上浮 12%：柱子不会贴着右边界，轴标签也有地方放
        max: function (v) { return Math.ceil(v.max * 1.12 * 10) / 10; },
        min: function (v) { return Math.floor(v.min * 1.15 * 10) / 10; },
        axisLine: { lineStyle: { color: LINE } },
        axisLabel: { color: MUTED, fontSize: 11 },
        splitLine: { lineStyle: { color: "#F2ECEA" } }
      },
      yAxis: {
        type: "category", data: names,
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: INK, fontSize: 11.5 }
      },
      series: [
        { name: "官方体感", type: "bar", data: official, barWidth: 7,
          itemStyle: { borderRadius: [0, 3, 3, 0] } },
        { name: "复算 AT", type: "scatter", data: computed, symbolSize: 7,
          itemStyle: { color: "#fff", borderColor: "#8A8A8A", borderWidth: 1.2 } }
      ]
    });
  }

  /* ---------- 图 2：温湿度热力 ---------- */
  function chartHeat() {
    var xs = [], ys = [], vals = [];
    var hums = {}, temps = {};
    DATA.heat.forEach(function (d) {
      hums[d[0]] = 1; temps[d[1]] = 1;
      xs.push(d[0]); ys.push(d[1]); vals.push(d[2]);
    });
    var hList = Object.keys(hums).map(Number).sort(function (a, b) { return a - b; });
    var tList = Object.keys(temps).map(Number).sort(function (a, b) { return a - b; });
    var data = DATA.heat.map(function (d) {
      return [hList.indexOf(d[0]), tList.indexOf(d[1]), d[2], d[3]];
    });

    charts.heat = echarts.init($("chart-heat"));
    charts.heat.setOption({
      grid: { left: 52, right: 30, top: 12, bottom: 62 },
      tooltip: {
        formatter: function (p) {
          return "湿度 " + hList[p.data[0]] + "% · 气温 " + tList[p.data[1]] + " ℃<br/>" +
                 "ΔT 中位数 <b>" + sign(p.data[2]) + " ℃</b><br/>" +
                 "样本 " + p.data[3].toLocaleString() + " 条";
        }
      },
      xAxis: {
        type: "category", data: hList, name: "湿度 %",
        nameLocation: "middle", nameGap: 28,
        nameTextStyle: { color: MUTED, fontSize: 11 },
        axisLine: { lineStyle: { color: LINE } },
        axisLabel: { color: MUTED, fontSize: 10.5 },
        splitArea: { show: false }
      },
      yAxis: {
        type: "category", data: tList, name: "气温 ℃",
        nameTextStyle: { color: MUTED, fontSize: 11 },
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: MUTED, fontSize: 10.5 }
      },
      visualMap: {
        min: -7, max: 7, calculable: false, orient: "horizontal",
        left: "center", bottom: 4, itemWidth: 10, itemHeight: 90,
        textStyle: { color: MUTED, fontSize: 10.5 },
        inRange: { color: ["#2C5F8A", "#7FA8C4", "#F5F1EC", "#E0A08F", "#B93A2C"] }
      },
      series: [{
        type: "heatmap", data: data,
        label: { show: true, fontSize: 9, color: "#3A2A28",
                 formatter: function (p) { return p.data[2].toFixed(1); } },
        itemStyle: { borderColor: "#fff", borderWidth: 1.5 },
        emphasis: { itemStyle: { borderColor: INK, borderWidth: 1.5 } }
      }]
    });
  }

  /* ---------- 图 3：月度节律 ---------- */
  function chartMonth() {
    var series = ["热带", "北温带", "南温带"].filter(function (b) { return DATA.bands[b]; })
      .map(function (b) {
        return {
          name: b, type: "line", smooth: true, symbol: "none",
          data: DATA.bands[b],
          lineStyle: { width: 2.2, color: BAND_COLOR[b] },
          itemStyle: { color: BAND_COLOR[b] },
          areaStyle: { color: BAND_COLOR[b], opacity: 0.06 }
        };
      });

    charts.month = echarts.init($("chart-month"));
    charts.month.setOption({
      grid: { left: 50, right: 34, top: 30, bottom: 34 },
      tooltip: { trigger: "axis", valueFormatter: function (v) { return sign(v) + " ℃"; } },
      legend: { data: series.map(function (s) { return s.name; }), top: 0, right: 6,
                itemWidth: 12, itemHeight: 8, textStyle: { color: MUTED, fontSize: 11 } },
      xAxis: {
        type: "category", data: DATA.months.map(function (m) { return m.slice(2); }),
        axisLine: { lineStyle: { color: LINE } },
        axisLabel: { color: MUTED, fontSize: 10, interval: 5 }
      },
      yAxis: {
        type: "value", name: "ΔT ℃", nameTextStyle: { color: MUTED, fontSize: 11 },
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: MUTED, fontSize: 10.5 },
        splitLine: { lineStyle: { color: "#F2ECEA" } }
      },
      series: series
    });
  }

  /* ---------- 图 4：城市分型散点 ---------- */
  function chartScatter() {
    var series = TYPE_ORDER.map(function (t) {
      var pts = DATA.cities.filter(function (c) { return c.type === t; })
        .map(function (c) { return [c.dt, c.spread, c.city, c.humidity, c.wind]; });
      return {
        name: t, type: "scatter", data: pts, symbolSize: 9,
        itemStyle: { color: TYPE_COLOR[t], opacity: 0.82,
                     borderColor: "#fff", borderWidth: 0.6 }
      };
    });

    charts.scatter = echarts.init($("chart-scatter"));
    charts.scatter.setOption({
      grid: { left: 56, right: 38, top: 34, bottom: 44 },
      tooltip: {
        formatter: function (p) {
          return "<b>" + p.data[2] + "</b>（" + p.seriesName + "）<br/>" +
                 "偏离 " + sign(p.data[0]) + " ℃<br/>" +
                 "离散度 " + fmt(p.data[1]) + " ℃<br/>" +
                 "湿度 " + fmt(p.data[3], 0) + "% · 风速 " + fmt(p.data[4]) + " km/h";
        }
      },
      legend: { data: TYPE_ORDER, top: 0, right: 6, itemWidth: 10, itemHeight: 10,
                textStyle: { color: MUTED, fontSize: 11 } },
      xAxis: {
        type: "value", name: "偏离水平 ΔT（℃）", nameLocation: "middle", nameGap: 28,
        nameTextStyle: { color: MUTED, fontSize: 11 },
        axisLine: { lineStyle: { color: LINE } },
        axisLabel: { color: MUTED, fontSize: 10.5 },
        splitLine: { lineStyle: { color: "#F2ECEA" } }
      },
      yAxis: {
        type: "value", name: "离散度 P90−P10（℃）",
        nameTextStyle: { color: MUTED, fontSize: 11 },
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: MUTED, fontSize: 10.5 },
        splitLine: { lineStyle: { color: "#F2ECEA" } }
      },
      series: series
    });
  }

  /* ---------- 质量 ---------- */
  function renderQuality() {
    var sc = DATA.statusCount;
    $("quality-summary").innerHTML =
      qcard("pass", sc["通过"] || 0, "项通过") +
      qcard("warn", sc["警告"] || 0, "项警告") +
      qcard("fail", sc["不通过"] || 0, "项不通过");

    function qcard(k, n, label) {
      return '<div class="qcard ' + k + '"><div class="n">' + n +
             '</div><div class="l">' + label + "</div></div>";
    }

    var box = $("status-filters");
    box.innerHTML = "";
    ["通过", "警告", "不通过"].forEach(function (s) {
      var b = document.createElement("button");
      b.className = "chip on";
      b.dataset.status = s;
      b.textContent = s + "（" + (sc[s] || 0) + "）";
      b.onclick = function () {
        if (state.status.has(s)) state.status.delete(s);
        else state.status.add(s);
        if (state.status.size === 0) state.status = new Set(["通过", "警告", "不通过"]);
        box.querySelectorAll(".chip").forEach(function (x) {
          x.classList.toggle("on", state.status.has(x.dataset.status));
        });
        renderQualityRows();
      };
      box.appendChild(b);
    });
    renderQualityRows();
  }

  function renderQualityRows() {
    var cls = { "通过": "pass", "警告": "warn", "不通过": "fail" };
    var rows = DATA.checks.filter(function (c) { return state.status.has(c.status); })
      .map(function (c) {
        return "<tr>" +
          '<td style="font-variant-numeric:tabular-nums">' + c.id + "</td>" +
          "<td>" + c.dim + "</td>" +
          "<td>" + c.item + "</td>" +
          '<td style="color:#5B4B48">' + c.result + "</td>" +
          '<td><span class="badge ' + (cls[c.status] || "") + '">' + c.status + "</span></td>" +
          "</tr>";
      }).join("");
    $("quality-body").innerHTML = rows ||
      '<tr><td colspan="5" style="padding:24px;text-align:center;color:#888">没有匹配项</td></tr>';
  }

  /* ---------- 导航高亮 ---------- */
  function initNav() {
    var links = document.querySelectorAll(".nav-links a");
    var secs = ["overview", "explore", "charts", "quality", "about"].map(function (id) {
      return document.getElementById(id);
    });
    window.addEventListener("scroll", function () {
      var y = window.scrollY + 120, cur = 0;
      secs.forEach(function (s, i) { if (s && s.offsetTop <= y) cur = i; });
      links.forEach(function (l, i) { l.classList.toggle("active", i === cur); });
    }, { passive: true });
  }

  /* ---------- 启动 ---------- */
  function boot() {
    renderHeadline();
    renderTypeFilters();
    renderCities();
    renderQuality();
    chartRank();
    chartHeat();
    chartMonth();
    chartScatter();
    initNav();

    $("search").addEventListener("input", function (e) {
      state.q = e.target.value;
      renderCities();
    });
    $("sort").addEventListener("change", function (e) {
      state.sort = e.target.value;
      renderCities();
    });

    var t;
    window.addEventListener("resize", function () {
      clearTimeout(t);
      t = setTimeout(function () {
        Object.keys(charts).forEach(function (k) { charts[k].resize(); });
      }, 150);
    });
  }

  function fail(msg) {
    document.querySelector(".hero-sub").innerHTML =
      "数据加载失败：" + msg +
      "。请检查 web/data/ 下是否有 site.inline.js 或 site.json。";
  }

  /* 两种加载方式，任一成功即可：
     1) data/site.inline.js —— 数据内嵌成 JS 变量，双击 index.html 也能用
        （file:// 下 fetch 会被同源策略拦截，但 <script> 不受影响）
     2) data/site.json      —— 走 fetch，需要本地服务器
     先试内嵌，它在两种打开方式下都能工作。 */
  function loadInline(done) {
    var s = document.createElement("script");
    s.src = "data/site.inline.js";
    s.onload = function () {
      if (window.__SITE_DATA__) { DATA = window.__SITE_DATA__; done(true); }
      else done(false);
    };
    s.onerror = function () { done(false); };
    document.head.appendChild(s);
  }

  function loadJson(done) {
    try {
      fetch("data/site.json")
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        })
        .then(function (d) { DATA = d; done(true); })
        .catch(function () { done(false); });
    } catch (e) {
      done(false);
    }
  }

  loadInline(function (ok) {
    if (ok) { boot(); return; }
    loadJson(function (ok2) {
      if (ok2) { boot(); return; }
      fail("内嵌数据与 JSON 都没读到");
    });
  });
})();