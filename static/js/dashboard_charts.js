/* Interactive SQLite-backed Analytics Renderer for BriefReady
   Zero external CDN dependencies; pure accessible SVG + HTML tooltips.
   Supports date-range & granularity filters, legends, empty/loading/error states. */

(function () {
  "use strict";

  var COLORS = {
    navy: "#102B63",
    blue: "#1769E0",
    purple: "#6941C6",
    teal: "#0D9488",
    amber: "#D97706",
    red: "#D92D20",
    slate: "#64748B",
    lightBlue: "#EAF2FF",
  };

  var STATUS_COLOR = {
    received: COLORS.blue,
    reviewing: COLORS.navy,
    clarification_needed: COLORS.amber,
    quoted: COLORS.purple,
    accepted: COLORS.teal,
    pending: COLORS.blue,
    declined: COLORS.red,
    superseded: COLORS.slate,
    published: COLORS.teal,
    draft: COLORS.slate,
  };

  var tooltipEl = null;

  function formatIstTimestamp(value) {
    var raw = String(value || "").trim();
    if (!raw) return "";
    var date = new Date(raw.replace(" ", "T") + "Z");
    if (Number.isNaN(date.getTime())) return raw;
    var parts = new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    }).formatToParts(date).reduce(function (result, part) {
      result[part.type] = part.value;
      return result;
    }, {});
    return parts.day + "-" + parts.month + "-" + parts.year + " " + parts.hour + ":" + parts.minute + " " + parts.dayPeriod;
  }

  function ensureTooltip() {
    if (!tooltipEl) {
      tooltipEl = document.createElement("div");
      tooltipEl.className = "chart-tooltip";
      tooltipEl.setAttribute("role", "tooltip");
      tooltipEl.hidden = true;
      document.body.appendChild(tooltipEl);
    }
    return tooltipEl;
  }

  function showTooltip(evt, text) {
    var tip = ensureTooltip();
    tip.textContent = text;
    tip.hidden = false;
    var x = (evt.clientX || 120) + 12;
    var y = (evt.clientY || 120) - 28;
    tip.style.left = Math.min(x, window.innerWidth - 260) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }

  function hideTooltip() {
    if (tooltipEl) tooltipEl.hidden = true;
  }

  function clearEl(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function makeSvg(tag, attrs) {
    var el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        el.setAttribute(k, String(attrs[k]));
      });
    }
    return el;
  }

  function emptyState(container, msg) {
    clearEl(container);
    var div = document.createElement("div");
    div.className = "chart-empty";
    div.textContent = msg;
    container.appendChild(div);
  }

  function renderHorizontalBars(container, items, valueKey, labelKey, opts) {
    if (!container) return;
    opts = opts || {};
    var rows = (items || []).filter(function (i) { return Number(i[valueKey] || 0) >= 0; });
    var total = rows.reduce(function (s, i) { return s + Number(i[valueKey] || 0); }, 0);
    if (!rows.length || (opts.requirePositive !== false && total === 0)) {
      emptyState(container, opts.emptyText || "No records for this selection yet.");
      return;
    }
    clearEl(container);
    var maxVal = Math.max.apply(null, rows.map(function (i) { return Number(i[valueKey] || 0); })) || 1;
    var wrap = document.createElement("div");
    wrap.style.display = "flex";
    wrap.style.flexDirection = "column";
    wrap.style.gap = "0.55rem";
    wrap.setAttribute("role", "img");
    wrap.setAttribute("aria-label", opts.ariaLabel || "Bar chart");

    rows.forEach(function (item) {
      var val = Number(item[valueKey] || 0);
      var pct = Math.max(val > 0 ? 3 : 0, Math.round((val / maxVal) * 100));
      var row = document.createElement("div");
      row.style.cursor = "pointer";

      var head = document.createElement("div");
      head.style.display = "flex";
      head.style.justifyContent = "space-between";
      head.style.fontSize = "0.82rem";
      head.style.marginBottom = "0.2rem";

      var lbl = document.createElement("span");
      lbl.textContent = String(item[labelKey] || "");
      lbl.style.fontWeight = "600";

      var num = document.createElement("span");
      num.textContent = opts.formatValue ? opts.formatValue(val, item) : String(val);
      num.style.color = "var(--text-muted)";

      head.appendChild(lbl);
      head.appendChild(num);

      var track = document.createElement("div");
      track.style.height = "10px";
      track.style.borderRadius = "999px";
      track.style.background = "var(--bg-muted)";
      track.style.overflow = "hidden";

      var fill = document.createElement("div");
      fill.style.height = "100%";
      fill.style.width = pct + "%";
      fill.style.borderRadius = "999px";
      fill.style.background = opts.colorFn ? opts.colorFn(item) : (STATUS_COLOR[item.key] || COLORS.blue);
      fill.style.transition = "width 240ms ease";

      track.appendChild(fill);
      row.appendChild(head);
      row.appendChild(track);

      var tipText = opts.tooltipFn
        ? opts.tooltipFn(item)
        : String(item[labelKey] || "") + ": " + (opts.formatValue ? opts.formatValue(val, item) : String(val));
      row.addEventListener("mousemove", function (e) { showTooltip(e, tipText); });
      row.addEventListener("mouseleave", hideTooltip);
      wrap.appendChild(row);
    });
    container.appendChild(wrap);
  }

  function renderDonut(container, items, opts) {
    if (!container) return;
    opts = opts || {};
    var rows = (items || []).filter(function (i) { return Number(i.count || 0) > 0; });
    var total = rows.reduce(function (s, i) { return s + Number(i.count || 0); }, 0);
    if (!rows.length || total === 0) {
      emptyState(container, opts.emptyText || "No records for this selection yet.");
      return;
    }
    clearEl(container);
    var size = 148;
    var r = 52;
    var cx = size / 2;
    var cy = size / 2;
    var circumference = 2 * Math.PI * r;

    var flex = document.createElement("div");
    flex.style.display = "flex";
    flex.style.flexWrap = "wrap";
    flex.style.alignItems = "center";
    flex.style.gap = "1rem";

    var svg = makeSvg("svg", {
      viewBox: "0 0 " + size + " " + size,
      width: size,
      height: size,
      role: "img",
      "aria-label": opts.ariaLabel || "Donut chart",
    });

    var offset = 0;
    rows.forEach(function (item) {
      var val = Number(item.count || 0);
      var seg = (val / total) * circumference;
      var color = STATUS_COLOR[item.key] || COLORS.blue;
      var circle = makeSvg("circle", {
        cx: cx,
        cy: cy,
        r: r,
        fill: "none",
        stroke: color,
        "stroke-width": 20,
        "stroke-dasharray": seg + " " + circumference,
        "stroke-dashoffset": -offset,
        transform: "rotate(-90 " + cx + " " + cy + ")",
        style: "cursor:pointer;",
      });
      var pct = Math.round((val / total) * 100);
      circle.addEventListener("mousemove", function (e) {
        showTooltip(e, item.label + ": " + val + " (" + pct + "%)");
      });
      circle.addEventListener("mouseleave", hideTooltip);
      svg.appendChild(circle);
      offset += seg;
    });

    var centerText = makeSvg("text", {
      x: cx,
      y: cy - 2,
      "text-anchor": "middle",
      fill: "var(--text-primary)",
      "font-size": "20",
      "font-weight": "700",
    });
    centerText.textContent = String(total);
    var subText = makeSvg("text", {
      x: cx,
      y: cy + 16,
      "text-anchor": "middle",
      fill: "var(--text-muted)",
      "font-size": "10",
    });
    subText.textContent = "TOTAL";
    svg.appendChild(centerText);
    svg.appendChild(subText);

    var legend = document.createElement("div");
    legend.className = "chart-legend";
    legend.style.flexDirection = "column";
    legend.style.marginTop = "0";
    rows.forEach(function (item) {
      var li = document.createElement("div");
      li.className = "legend-item";
      var sw = document.createElement("span");
      sw.className = "legend-swatch";
      sw.style.background = STATUS_COLOR[item.key] || COLORS.blue;
      var txt = document.createElement("span");
      var pct = Math.round((Number(item.count || 0) / total) * 100);
      txt.textContent = item.label + ": " + item.count + " (" + pct + "%)";
      li.appendChild(sw);
      li.appendChild(txt);
      legend.appendChild(li);
    });

    flex.appendChild(svg);
    flex.appendChild(legend);
    container.appendChild(flex);
  }

  function renderLineChart(container, points, valueKey, opts) {
    if (!container) return;
    opts = opts || {};
    var rows = points || [];
    if (!rows.length) {
      emptyState(container, opts.emptyText || "No time-series data for this period.");
      return;
    }
    clearEl(container);
    var w = 480;
    var h = 165;
    var padL = 38;
    var padR = 16;
    var padT = 16;
    var padB = 34;
    var plotW = w - padL - padR;
    var plotH = h - padT - padB;
    var maxVal = Math.max.apply(null, rows.map(function (p) { return Number(p[valueKey] || 0); }));
    if (!maxVal || maxVal <= 0) maxVal = 1;

    var svg = makeSvg("svg", {
      viewBox: "0 0 " + w + " " + h,
      width: "100%",
      role: "img",
      "aria-label": opts.ariaLabel || "Trend line chart",
    });

    // Horizontal grid lines
    [0, 0.5, 1].forEach(function (frac) {
      var y = padT + plotH - frac * plotH;
      svg.appendChild(makeSvg("line", {
        x1: padL, y1: y, x2: w - padR, y2: y,
        stroke: "var(--border-subtle)", "stroke-dasharray": "3 3",
      }));
      var t = makeSvg("text", {
        x: padL - 6, y: y + 4, "text-anchor": "end",
        fill: "var(--text-muted)", "font-size": "10",
      });
      var labelNum = maxVal * frac;
      t.textContent = opts.yFormat ? opts.yFormat(labelNum) : String(Math.round(labelNum * 10) / 10);
      svg.appendChild(t);
    });

    var color = opts.color || COLORS.blue;
    var coords = rows.map(function (p, idx) {
      var x = rows.length === 1 ? padL + plotW / 2 : padL + (idx / (rows.length - 1)) * plotW;
      var y = padT + plotH - (Number(p[valueKey] || 0) / maxVal) * plotH;
      return { x: x, y: y, item: p };
    });

    if (coords.length > 1) {
      var d = coords.map(function (c, i) { return (i === 0 ? "M" : "L") + c.x + " " + c.y; }).join(" ");
      svg.appendChild(makeSvg("path", {
        d: d, fill: "none", stroke: color, "stroke-width": 2.5, "stroke-linejoin": "round",
      }));
    }

    coords.forEach(function (c, idx) {
      var dot = makeSvg("circle", {
        cx: c.x, cy: c.y, r: 4.5, fill: color, stroke: "var(--bg-surface)", "stroke-width": 1.5,
        style: "cursor:pointer;",
      });
      var val = Number(c.item[valueKey] || 0);
      var tip = c.item.label + ": " + (opts.formatValue ? opts.formatValue(val, c.item) : String(val));
      dot.addEventListener("mousemove", function (e) { showTooltip(e, tip); });
      dot.addEventListener("mouseleave", hideTooltip);
      svg.appendChild(dot);

      if (rows.length <= 8 || idx === 0 || idx === rows.length - 1 || idx % Math.ceil(rows.length / 6) === 0) {
        var lbl = makeSvg("text", {
          x: c.x, y: h - 10, "text-anchor": "middle",
          fill: "var(--text-muted)", "font-size": "9.5",
        });
        lbl.textContent = String(c.item.label || "");
        svg.appendChild(lbl);
      }
    });

    container.appendChild(svg);
  }

  function renderStackedCategoryBars(container, rows) {
    if (!container) return;
    if (!rows || !rows.length) {
      emptyState(container, "No design listings created yet.");
      return;
    }
    clearEl(container);
    var maxTotal = Math.max.apply(null, rows.map(function (r) { return Math.max(Number(r.total || 0), Number(r.requests || 0)); })) || 1;
    var wrap = document.createElement("div");
    wrap.style.display = "flex";
    wrap.style.flexDirection = "column";
    wrap.style.gap = "0.7rem";

    rows.forEach(function (r) {
      var box = document.createElement("div");
      var head = document.createElement("div");
      head.style.display = "flex";
      head.style.justifyContent = "space-between";
      head.style.fontSize = "0.82rem";
      head.style.marginBottom = "0.25rem";

      var cat = document.createElement("strong");
      cat.textContent = r.category;
      var meta = document.createElement("span");
      meta.style.color = "var(--text-muted)";
      meta.textContent = r.published + " published · " + r.draft + " draft · " + (r.requests || 0) + " reqs";
      head.appendChild(cat);
      head.appendChild(meta);

      var bar = document.createElement("div");
      bar.style.display = "flex";
      bar.style.height = "11px";
      bar.style.borderRadius = "999px";
      bar.style.overflow = "hidden";
      bar.style.background = "var(--bg-muted)";

      var pubPct = (Number(r.published || 0) / maxTotal) * 100;
      var drfPct = (Number(r.draft || 0) / maxTotal) * 100;

      if (pubPct > 0) {
        var pubSeg = document.createElement("div");
        pubSeg.style.width = pubPct + "%";
        pubSeg.style.background = COLORS.teal;
        pubSeg.addEventListener("mousemove", function (e) { showTooltip(e, r.category + " published: " + r.published); });
        pubSeg.addEventListener("mouseleave", hideTooltip);
        bar.appendChild(pubSeg);
      }
      if (drfPct > 0) {
        var drfSeg = document.createElement("div");
        drfSeg.style.width = drfPct + "%";
        drfSeg.style.background = COLORS.slate;
        drfSeg.addEventListener("mousemove", function (e) { showTooltip(e, r.category + " draft: " + r.draft); });
        drfSeg.addEventListener("mouseleave", hideTooltip);
        bar.appendChild(drfSeg);
      }

      box.appendChild(head);
      box.appendChild(bar);
      wrap.appendChild(box);
    });

    var legend = document.createElement("div");
    legend.className = "chart-legend";
    [["Published", COLORS.teal], ["Draft", COLORS.slate]].forEach(function (pair) {
      var item = document.createElement("span");
      item.className = "legend-item";
      var sw = document.createElement("span");
      sw.className = "legend-swatch";
      sw.style.background = pair[1];
      item.appendChild(sw);
      item.appendChild(document.createTextNode(pair[0]));
      legend.appendChild(item);
    });
    container.appendChild(wrap);
    container.appendChild(legend);
  }

  function renderTimeline(container, items) {
    if (!container) return;
    if (!items || !items.length) {
      emptyState(container, "No recent activity recorded yet.");
      return;
    }
    clearEl(container);
    var ul = document.createElement("ul");
    ul.className = "activity-timeline";
    items.forEach(function (item) {
      var li = document.createElement("li");
      var left = document.createElement("div");
      var title = document.createElement("strong");
      title.textContent = item.title;
      var detail = document.createElement("div");
      detail.style.fontSize = "0.78rem";
      detail.style.color = "var(--text-muted)";
      detail.textContent = item.detail;
      left.appendChild(title);
      left.appendChild(detail);

      var ts = document.createElement("span");
      ts.style.fontSize = "0.74rem";
      ts.style.color = "var(--text-muted)";
      ts.style.whiteSpace = "nowrap";
      ts.textContent = formatIstTimestamp(item.timestamp);

      li.appendChild(left);
      li.appendChild(ts);
      ul.appendChild(li);
    });
    container.appendChild(ul);
  }

  function renderCommitments(container, rows) {
    if (!container) return;
    if (!rows || !rows.length) {
      emptyState(container, "No accepted quotations yet (commitments are calculated only from accepted quotes).");
      return;
    }
    clearEl(container);
    var wrap = document.createElement("div");
    wrap.style.display = "grid";
    wrap.style.gridTemplateColumns = "repeat(auto-fit, minmax(180px, 1fr))";
    wrap.style.gap = "0.75rem";
    rows.forEach(function (r) {
      var card = document.createElement("div");
      card.style.padding = "0.85rem";
      card.style.borderRadius = "10px";
      card.style.background = "var(--bg-subtle)";
      card.style.border = "1px solid var(--border-subtle)";
      var label = document.createElement("div");
      label.style.fontSize = "0.76rem";
      label.style.color = "var(--text-muted)";
      label.textContent = "Accepted Commitment (" + r.currency + ")";
      var val = document.createElement("div");
      val.style.fontSize = "1.35rem";
      val.style.fontWeight = "800";
      val.style.color = "var(--brand-navy)";
      val.textContent = r.currency + " " + Number(r.committed_total || 0).toFixed(2);
      var sub = document.createElement("div");
      sub.style.fontSize = "0.75rem";
      sub.style.color = "var(--text-muted)";
      sub.textContent = r.accepted_count + " accepted quotation(s) — not payment tracked";
      card.appendChild(label);
      card.appendChild(val);
      card.appendChild(sub);
      wrap.appendChild(card);
    });
    container.appendChild(wrap);
  }

  function renderAllCharts(data) {
    var byId = function (id) { return document.getElementById(id); };
    if (data.role === "client") {
      renderHorizontalBars(byId("chart-requests-status"), data.requests_by_status, "count", "label", {
        ariaLabel: "Requests by status", emptyText: "No customization requests submitted yet.",
      });
      renderLineChart(byId("chart-requests-time"), data.requests_over_time, "count", {
        color: COLORS.blue, ariaLabel: "Requests over time",
      });
      renderLineChart(byId("chart-quotes-time"), data.quotations_over_time, "count", {
        color: COLORS.purple, ariaLabel: "Quotations received over time",
      });
      renderDonut(byId("chart-quotations-status"), data.quotations_by_status, {
        ariaLabel: "Quotation status breakdown", emptyText: "No quotations received yet.",
      });
      renderHorizontalBars(byId("chart-price-compare"), data.quoted_price_comparison, "quoted_price", "label", {
        colorFn: function (i) { return STATUS_COLOR[i.status] || COLORS.purple; },
        formatValue: function (v, i) { return i.currency + " " + v.toFixed(2) + " (v" + i.version + ")"; },
        tooltipFn: function (i) { return i.full_title + ": " + i.currency + " " + i.quoted_price.toFixed(2) + " (" + i.status + ")"; },
        emptyText: "No quotations received to compare yet.",
      });
      renderHorizontalBars(byId("chart-project-progress"), data.project_progress, "progress_percent", "title", {
        requirePositive: false,
        colorFn: function () { return COLORS.teal; },
        formatValue: function (v, i) { return v + "% · " + i.status.replace(/_/g, " "); },
        emptyText: "No active project workspaces yet (created when you accept a quotation).",
      });
      renderLineChart(byId("chart-readiness-history"), data.readiness_history, "score", {
        color: COLORS.teal, ariaLabel: "Requirement readiness history",
        formatValue: function (v, i) { return v + "% (" + i.overall_status + ")"; },
        yFormat: function (v) { return Math.round(v) + "%"; },
        emptyText: "Run AI Clarification while signed in to track requirement readiness over time.",
      });
      renderTimeline(byId("chart-recent-activity"), data.recent_activity);
      renderLineChart(byId("chart-monthly-activity"), data.monthly_activity, "requests", {
        color: COLORS.navy, ariaLabel: "Monthly request activity",
        formatValue: function (v, i) { return v + " request(s), " + i.projects + " project(s)"; },
      });
      renderCommitments(byId("chart-spending-commitments"), data.spending_commitments);
    } else if (data.role === "freelancer") {
      renderLineChart(byId("chart-requests-time"), data.requests_over_time, "count", {
        color: COLORS.blue, ariaLabel: "Incoming requests over time",
      });
      renderHorizontalBars(byId("chart-requests-status"), data.requests_by_status, "count", "label", {
        ariaLabel: "Incoming request status distribution",
      });
      renderDonut(byId("chart-published-draft"), data.published_vs_draft, {
        ariaLabel: "Published vs draft designs",
      });
      renderStackedCategoryBars(byId("chart-designs-category"), data.designs_by_category);
      renderDonut(byId("chart-quotations-status"), data.quotations_by_status, {
        ariaLabel: "Quotation status distribution",
      });
      renderLineChart(byId("chart-quoted-value-time"), data.quoted_value_over_time, "quoted_value", {
        color: COLORS.purple, ariaLabel: "Quoted value over time",
        formatValue: function (v, i) { return "Quoted: " + v.toFixed(2) + " (" + i.count + " quote(s))"; },
      });
      renderHorizontalBars(byId("chart-top-categories"), data.most_requested_categories, "count", "category", {
        colorFn: function () { return COLORS.blue; },
        emptyText: "No incoming category requests yet.",
      });
      renderHorizontalBars(byId("chart-project-workload"), data.project_workload, "progress_percent", "title", {
        requirePositive: false,
        colorFn: function () { return COLORS.teal; },
        formatValue: function (v, i) { return v + "% · " + i.status.replace(/_/g, " "); },
        emptyText: "No active project workspaces yet.",
      });
      renderTimeline(byId("chart-recent-client-activity"), data.recent_client_activity);

      var accEl = byId("kpi-acceptance-rate");
      if (accEl) {
        accEl.textContent = data.acceptance_rate_percent !== null && data.acceptance_rate_percent !== undefined
          ? data.acceptance_rate_percent + "%"
          : "N/A";
      }
      var avgQuoteEl = byId("chart-avg-quote");
      if (avgQuoteEl) {
        renderHorizontalBars(avgQuoteEl, data.average_quote_by_currency, "avg_quoted_value", "currency", {
          colorFn: function () { return COLORS.purple; },
          formatValue: function (v, i) { return i.currency + " " + v.toFixed(2) + " avg (" + i.total_quotes + " quotes)"; },
          emptyText: "No quotations submitted yet.",
        });
      }
      var perfEl = byId("chart-performance-stats");
      if (perfEl && data.performance_metrics) {
        clearEl(perfEl);
        var pm = data.performance_metrics;
        var text = document.createElement("div");
        text.style.fontSize = "0.86rem";
        text.style.lineHeight = "1.6";
        var hText = pm.avg_hours_to_first_quote !== null ? pm.avg_hours_to_first_quote + " hrs" : "Insufficient timestamp data";
        var dText = pm.avg_estimated_delivery_days !== null ? pm.avg_estimated_delivery_days + " days" : "No quotes yet";
        var line1 = document.createElement("div");
        line1.textContent = "Avg time to first quote: " + hText + " (sample: " + pm.quoted_request_sample_size + ")";
        var line2 = document.createElement("div");
        line2.textContent = "Avg quoted delivery estimate: " + dText;
        var note = document.createElement("div");
        note.style.fontSize = "0.75rem";
        note.style.color = "var(--text-muted)";
        note.textContent = pm.note;
        text.appendChild(line1);
        text.appendChild(line2);
        text.appendChild(note);
        perfEl.appendChild(text);
      }
    }
  }

  function init() {
    var root = document.getElementById("dashboard-charts");
    var dataEl = document.getElementById("dashboard-chart-data");
    if (!root || !dataEl) return;

    try {
      var initialData = JSON.parse(dataEl.textContent || "{}");
      renderAllCharts(initialData);
    } catch (_err) {
      /* ignore malformed initial script */
    }

    var endpoint = root.getAttribute("data-chart-url");
    var rangeSel = document.getElementById("analytics-range");
    var granSel = document.getElementById("analytics-granularity");
    var refreshBtn = document.getElementById("analytics-refresh");
    var statusEl = document.getElementById("analytics-status");

    function loadFiltered() {
      if (!endpoint) return;
      var range = rangeSel ? rangeSel.value : "all";
      var gran = granSel ? granSel.value : "month";
      if (statusEl) statusEl.textContent = "Loading…";
      var url = endpoint + "?range=" + encodeURIComponent(range) + "&granularity=" + encodeURIComponent(gran);
      fetch(url, { credentials: "same-origin" })
        .then(function (r) {
          if (!r.ok) throw new Error("HTTP " + r.status);
          return r.json();
        })
        .then(function (data) {
          renderAllCharts(data);
          if (statusEl) statusEl.textContent = "Live SQLite · IST";
        })
        .catch(function () {
          if (statusEl) statusEl.textContent = "Unable to refresh analytics.";
        });
    }

    if (rangeSel) rangeSel.addEventListener("change", loadFiltered);
    if (granSel) granSel.addEventListener("change", loadFiltered);
    if (refreshBtn) refreshBtn.addEventListener("click", loadFiltered);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
