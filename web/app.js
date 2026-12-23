(() => {
  "use strict";

  const PAGE_SIZE = 15;

  const state = {
    chartWindow: 60,
    statusFilter: "ALL",
    offset: 0,
    totalLogs: 0,
    alertThreshold: 35.0,
    samplingRate: 2.0,
    monitoringActive: true,
    chartSeries: [],
    lastTemp: null,
    settingsDirty: false,
    pollTimer: null,
    hoveredIndex: -1,
    toastTimer: null,
  };

  // DOM refs
  const el = {
    sourceLabel: document.getElementById("sourceLabel"),
    liveBadge: document.getElementById("liveBadge"),
    liveText: document.getElementById("liveText"),
    toggleMonitorBtn: document.getElementById("toggleMonitorBtn"),
    toggleMonitorLabel: document.getElementById("toggleMonitorLabel"),
    toggleIcon: document.getElementById("toggleIcon"),
    themeToggleBtn: document.getElementById("themeToggleBtn"),
    errorBanner: document.getElementById("errorBanner"),
    errorBannerText: document.getElementById("errorBannerText"),

    currentTempCard: document.getElementById("currentTempCard"),
    currentStatusPill: document.getElementById("currentStatusPill"),
    currentTempValue: document.getElementById("currentTempValue"),
    currentTempMeta: document.getElementById("currentTempMeta"),
    avgTempValue: document.getElementById("avgTempValue"),
    windowMetaLabel: document.getElementById("windowMetaLabel"),
    rangeTempMeta: document.getElementById("rangeTempMeta"),
    alertCountValue: document.getElementById("alertCountValue"),
    alertRateLabel: document.getElementById("alertRateLabel"),
    totalCountLabel: document.getElementById("totalCountLabel"),
    thresholdValue: document.getElementById("thresholdValue"),
    intervalBadge: document.getElementById("intervalBadge"),
    uptimeMeta: document.getElementById("uptimeMeta"),

    chartFreshness: document.getElementById("chartFreshness"),
    chartStage: document.getElementById("chartStage"),
    tempChart: document.getElementById("tempChart"),
    chartEmpty: document.getElementById("chartEmpty"),
    chartTooltip: document.getElementById("chartTooltip"),

    settingsForm: document.getElementById("settingsForm"),
    thresholdRange: document.getElementById("thresholdRange"),
    thresholdInput: document.getElementById("thresholdInput"),
    thresholdPreview: document.getElementById("thresholdPreview"),
    intervalSelect: document.getElementById("intervalSelect"),
    saveSettingsBtn: document.getElementById("saveSettingsBtn"),
    settingsFeedback: document.getElementById("settingsFeedback"),
    dbNameMeta: document.getElementById("dbNameMeta"),
    sourceMeta: document.getElementById("sourceMeta"),
    monitorStateMeta: document.getElementById("monitorStateMeta"),

    logsSummaryText: document.getElementById("logsSummaryText"),
    logsTableBody: document.getElementById("logsTableBody"),
    pageInfo: document.getElementById("pageInfo"),
    prevPageBtn: document.getElementById("prevPageBtn"),
    nextPageBtn: document.getElementById("nextPageBtn"),
    clearLogsBtn: document.getElementById("clearLogsBtn"),

    confirmModal: document.getElementById("confirmModal"),
    cancelClearBtn: document.getElementById("cancelClearBtn"),
    confirmClearBtn: document.getElementById("confirmClearBtn"),
    toast: document.getElementById("toast"),
  };

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function formatTemp(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
      return "--.-";
    }
    return Number(value).toFixed(2);
  }

  function formatUptime(seconds) {
    const s = Math.max(0, Math.floor(seconds || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = s % 60;
    if (h > 0) return `${h}h ${m}m ${sec}s`;
    if (m > 0) return `${m}m ${sec}s`;
    return `${sec}s`;
  }

  function shortTime(timestamp) {
    if (!timestamp) return "";
    const parts = String(timestamp).split(" ");
    return parts.length > 1 ? parts[1] : timestamp;
  }

  function showToast(message) {
    el.toast.textContent = message;
    el.toast.classList.remove("hidden");
    clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => {
      el.toast.classList.add("hidden");
    }, 2600);
  }

  function setError(message) {
    if (message) {
      el.errorBannerText.textContent = message;
      el.errorBanner.classList.remove("hidden");
      el.liveBadge.className = "live-badge is-error";
      el.liveText.textContent = "Disconnected";
    } else {
      el.errorBanner.classList.add("hidden");
    }
  }

  function setMonitorBadge(active) {
    state.monitoringActive = active;
    el.toggleMonitorBtn.setAttribute("aria-pressed", String(active));
    if (active) {
      el.liveBadge.className = "live-badge is-live";
      el.liveText.textContent = "Live";
      el.toggleMonitorLabel.textContent = "Pause";
      el.toggleIcon.innerHTML =
        '<rect x="6" y="4" width="4" height="16"></rect><rect x="14" y="4" width="4" height="16"></rect>';
      el.monitorStateMeta.textContent = "Sampling active";
    } else {
      el.liveBadge.className = "live-badge is-paused";
      el.liveText.textContent = "Paused";
      el.toggleMonitorLabel.textContent = "Resume";
      el.toggleIcon.innerHTML = '<polygon points="6 4 20 12 6 20 6 4"></polygon>';
      el.monitorStateMeta.textContent = "Paused";
    }
  }

  function syncSettingsInputs(threshold, rate) {
    el.thresholdValue.textContent = Number(threshold).toFixed(1);
    el.intervalBadge.textContent = `${Number(rate)}s`;
    if (state.settingsDirty) return;
    el.thresholdInput.value = String(threshold);
    el.thresholdRange.value = String(Math.min(90, Math.max(15, threshold)));
    el.thresholdPreview.textContent = `${Number(threshold).toFixed(1)}°C`;

    // Match closest option or append if custom
    const rateStr = String(Number(rate));
    let matched = false;
    for (const opt of el.intervalSelect.options) {
      if (opt.value === rateStr) {
        opt.selected = true;
        matched = true;
        break;
      }
    }
    if (!matched) {
      const customOpt = document.createElement("option");
      customOpt.value = rateStr;
      customOpt.textContent = `${rateStr} seconds (custom)`;
      customOpt.selected = true;
      el.intervalSelect.appendChild(customOpt);
    }
  }

  async function fetchJson(url, options = {}) {
    const response = await fetch(url, {
      cache: "no-store",
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || `HTTP ${response.status}`);
    }
    return data;
  }

  async function refreshStatusAndChart() {
    const [status, chart] = await Promise.all([
      fetchJson("/api/status"),
      fetchJson(`/api/chart?limit=${state.chartWindow}`),
    ]);

    setError(null);
    state.alertThreshold = Number(status.alert_threshold);
    state.samplingRate = Number(status.sampling_rate);
    setMonitorBadge(Boolean(status.monitoring_active));

    el.sourceLabel.textContent = status.source_name;
    el.sourceMeta.textContent = status.source_name;
    el.dbNameMeta.textContent = status.db_path || "system_logs.db";
    el.uptimeMeta.textContent = `Uptime: ${formatUptime(status.uptime_seconds)}`;
    syncSettingsInputs(state.alertThreshold, state.samplingRate);

    // Current reading KPI
    const latest = status.latest;
    if (latest) {
      const temp = Number(latest.temperature);
      const isAlert = latest.status === "ALERT";
      el.currentTempValue.textContent = formatTemp(temp);
      el.currentStatusPill.textContent = isAlert ? "Alert" : "Normal";
      el.currentStatusPill.className = `status-pill ${isAlert ? "status-alert" : "status-normal"}`;
      el.currentTempCard.classList.toggle("is-alert", isAlert);

      let deltaText = "";
      if (state.lastTemp !== null && state.lastTemp !== temp) {
        const diff = temp - state.lastTemp;
        const sign = diff > 0 ? "+" : "";
        deltaText = ` · ${sign}${diff.toFixed(2)}°C`;
      }
      state.lastTemp = temp;
      el.currentTempMeta.textContent = `Last sample ${shortTime(latest.timestamp)}${deltaText}`;
    } else {
      el.currentTempValue.textContent = "--.-";
      el.currentStatusPill.textContent = "Empty";
      el.currentStatusPill.className = "status-pill status-neutral";
      el.currentTempCard.classList.remove("is-alert");
      el.currentTempMeta.textContent = "No readings stored yet";
      state.lastTemp = null;
    }

    // All-time alert KPI
    const statsAll = status.stats || {};
    el.alertCountValue.textContent = String(statsAll.alert_count ?? 0);
    el.alertRateLabel.textContent = `(${Number(statsAll.alert_rate ?? 0).toFixed(1)}%)`;
    el.totalCountLabel.textContent = `${statsAll.total_count ?? 0} total`;

    // Chart window KPI
    const statsWin = chart.stats || {};
    el.windowMetaLabel.textContent = `Last ${state.chartWindow}`;
    el.avgTempValue.textContent =
      statsWin.avg_temp !== null && statsWin.avg_temp !== undefined
        ? Number(statsWin.avg_temp).toFixed(2)
        : "--.-";
    el.rangeTempMeta.textContent =
      statsWin.min_temp !== null && statsWin.max_temp !== null
        ? `Min ${Number(statsWin.min_temp).toFixed(1)}°C · Max ${Number(statsWin.max_temp).toFixed(1)}°C`
        : "Min --.-°C · Max --.-°C";

    state.chartSeries = Array.isArray(chart.series) ? chart.series : [];
    el.chartFreshness.textContent = `Updated ${new Date().toLocaleTimeString()}`;
    renderChart();
  }

  async function refreshLogs() {
    const query = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(state.offset),
      status: state.statusFilter,
    });
    const data = await fetchJson(`/api/logs?${query.toString()}`);
    const items = Array.isArray(data.items) ? data.items : [];
    state.totalLogs = Number(data.total || 0);

    // Clamp offset if table shrank (e.g. cleared)
    if (state.offset >= state.totalLogs && state.totalLogs > 0) {
      state.offset = Math.max(0, Math.floor((state.totalLogs - 1) / PAGE_SIZE) * PAGE_SIZE);
      return refreshLogs();
    }

    if (items.length === 0) {
      el.logsTableBody.innerHTML =
        '<tr><td colspan="5" class="table-empty">No matching temperature logs found.</td></tr>';
      el.logsSummaryText.textContent = "Showing 0 readings";
    } else {
      const start = state.offset + 1;
      const end = state.offset + items.length;
      el.logsSummaryText.textContent = `Showing ${start}–${end} of ${state.totalLogs} readings`;

      const rowsHtml = items
        .map((row) => {
          const temp = Number(row.temperature);
          const diff = temp - state.alertThreshold;
          const diffSign = diff > 0 ? "+" : "";
          const diffClass = diff > 0 ? "delta-pos" : "delta-neg";
          const isAlert = row.status === "ALERT";
          return `
            <tr>
              <td class="mono">${row.id}</td>
              <td class="mono">${row.timestamp}</td>
              <td class="num mono">${temp.toFixed(2)} °C</td>
              <td class="num mono ${diffClass}">${diffSign}${diff.toFixed(2)} °C</td>
              <td>
                <span class="status-pill ${isAlert ? "status-alert" : "status-normal"}">
                  ${isAlert ? "Alert" : "Normal"}
                </span>
              </td>
            </tr>
          `;
        })
        .join("");
      el.logsTableBody.innerHTML = rowsHtml;
    }

    const totalPages = Math.max(1, Math.ceil(state.totalLogs / PAGE_SIZE));
    const currentPage = Math.min(totalPages, Math.floor(state.offset / PAGE_SIZE) + 1);
    el.pageInfo.textContent = `Page ${currentPage} of ${totalPages}`;
    el.prevPageBtn.disabled = state.offset <= 0;
    el.nextPageBtn.disabled = state.offset + PAGE_SIZE >= state.totalLogs;
  }

  // Canvas chart rendering (crisp DPI scaling, threshold line, hover crosshair)
  function getChartGeometry(width, height) {
    const pad = { top: 18, right: 32, bottom: 30, left: 48 };
    const plotW = Math.max(10, width - pad.left - pad.right);
    const plotH = Math.max(10, height - pad.top - pad.bottom);

    const series = state.chartSeries;
    const values = series.map((p) => Number(p.temperature));
    values.push(state.alertThreshold);
    let minVal = Math.min(...values);
    let maxVal = Math.max(...values);
    const span = Math.max(4, maxVal - minVal);
    minVal = Math.floor((minVal - span * 0.12) / 1) * 1;
    maxVal = Math.ceil((maxVal + span * 0.12) / 1) * 1;
    if (maxVal - minVal < 4) {
      maxVal = minVal + 4;
    }

    const xFor = (i) =>
      series.length <= 1
        ? pad.left + plotW / 2
        : pad.left + (i / (series.length - 1)) * plotW;
    const yFor = (val) => pad.top + ((maxVal - val) / (maxVal - minVal)) * plotH;

    return { pad, plotW, plotH, minVal, maxVal, xFor, yFor };
  }

  function renderChart() {
    const canvas = el.tempChart;
    const rect = el.chartStage.getBoundingClientRect();
    const width = Math.max(200, Math.floor(rect.width));
    const height = Math.max(160, Math.floor(rect.height));
    const dpr = window.devicePixelRatio || 1;

    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;

    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    const series = state.chartSeries;
    if (series.length === 0) {
      el.chartEmpty.classList.remove("hidden");
      el.chartTooltip.classList.add("hidden");
      return;
    }
    el.chartEmpty.classList.add("hidden");

    const accent = cssVar("--accent") || "#38bdf8";
    const alertColor = cssVar("--alert") || "#f43f5e";
    const gridColor = cssVar("--chart-grid") || "rgba(148,163,184,0.12)";
    const textColor = cssVar("--chart-text") || "#8392a5";
    const bgColor = cssVar("--bg-elevated") || "#11161d";

    const geo = getChartGeometry(width, height);
    const { pad, plotW, plotH, minVal, maxVal, xFor, yFor } = geo;

    // Horizontal grid lines + Y labels
    ctx.font = `11px ${cssVar("--font-mono")}`;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    const yTicks = 4;
    for (let i = 0; i <= yTicks; i++) {
      const val = minVal + ((maxVal - minVal) * i) / yTicks;
      const y = yFor(val);
      ctx.strokeStyle = gridColor;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(pad.left, y);
      ctx.lineTo(pad.left + plotW, y);
      ctx.stroke();

      ctx.fillStyle = textColor;
      ctx.fillText(`${val.toFixed(0)}°`, pad.left - 8, y);
    }

    // X labels (up to 5 ticks)
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    const step = Math.max(1, Math.floor((series.length - 1) / 4));
    for (let i = 0; i < series.length; i += step) {
      const x = xFor(i);
      ctx.fillStyle = textColor;
      ctx.fillText(shortTime(series[i].timestamp), x, pad.top + plotH + 9);
    }
    if ((series.length - 1) % step !== 0 && series.length > 1) {
      ctx.textAlign = "right";
      ctx.fillText(
        shortTime(series[series.length - 1].timestamp),
        pad.left + plotW,
        pad.top + plotH + 9
      );
      ctx.textAlign = "center";
    }

    // Alert threshold line
    const thresholdY = yFor(state.alertThreshold);
    if (thresholdY >= pad.top && thresholdY <= pad.top + plotH) {
      ctx.save();
      ctx.strokeStyle = alertColor;
      ctx.globalAlpha = 0.72;
      ctx.lineWidth = 1.5;
      ctx.setLineDash([5, 5]);
      ctx.beginPath();
      ctx.moveTo(pad.left, thresholdY);
      ctx.lineTo(pad.left + plotW, thresholdY);
      ctx.stroke();
      ctx.restore();

      ctx.fillStyle = alertColor;
      ctx.textAlign = "right";
      ctx.textBaseline = "bottom";
      ctx.font = `600 10px ${cssVar("--font-mono")}`;
      ctx.fillText(
        `Threshold ${state.alertThreshold.toFixed(1)}°C`,
        pad.left + plotW,
        Math.max(pad.top + 11, thresholdY - 4)
      );
    }

    // Gradient area fill
    const grad = ctx.createLinearGradient(0, pad.top, 0, pad.top + plotH);
    grad.addColorStop(0, "rgba(56, 189, 248, 0.24)");
    grad.addColorStop(1, "rgba(56, 189, 248, 0.0)");

    ctx.beginPath();
    ctx.moveTo(xFor(0), pad.top + plotH);
    series.forEach((pt, idx) => {
      ctx.lineTo(xFor(idx), yFor(Number(pt.temperature)));
    });
    ctx.lineTo(xFor(series.length - 1), pad.top + plotH);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    // Temperature line
    ctx.strokeStyle = accent;
    ctx.lineWidth = 2.2;
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    series.forEach((pt, idx) => {
      const x = xFor(idx);
      const y = yFor(Number(pt.temperature));
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Alert reading points
    series.forEach((pt, idx) => {
      if (pt.status !== "ALERT") return;
      const x = xFor(idx);
      const y = yFor(Number(pt.temperature));
      ctx.beginPath();
      ctx.arc(x, y, 3.6, 0, Math.PI * 2);
      ctx.fillStyle = alertColor;
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = bgColor;
      ctx.stroke();
    });

    // Hover crosshair & active point
    if (state.hoveredIndex >= 0 && state.hoveredIndex < series.length) {
      const pt = series[state.hoveredIndex];
      const hx = xFor(state.hoveredIndex);
      const hy = yFor(Number(pt.temperature));

      ctx.save();
      ctx.strokeStyle = textColor;
      ctx.globalAlpha = 0.35;
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 3]);
      ctx.beginPath();
      ctx.moveTo(hx, pad.top);
      ctx.lineTo(hx, pad.top + plotH);
      ctx.stroke();
      ctx.restore();

      const dotColor = pt.status === "ALERT" ? alertColor : accent;
      ctx.beginPath();
      ctx.arc(hx, hy, 5.2, 0, Math.PI * 2);
      ctx.fillStyle = dotColor;
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = bgColor;
      ctx.stroke();

      el.chartTooltip.innerHTML = `
        <div class="tooltip-temp" style="color:${dotColor}">${Number(pt.temperature).toFixed(2)} °C · ${pt.status}</div>
        <div class="tooltip-time">${pt.timestamp}</div>
      `;
      const clampedLeft = Math.max(76, Math.min(width - 76, hx));
      const topPos = Math.max(54, hy);
      el.chartTooltip.style.left = `${clampedLeft}px`;
      el.chartTooltip.style.top = `${topPos}px`;
      el.chartTooltip.classList.remove("hidden");
    } else {
      el.chartTooltip.classList.add("hidden");
    }
  }

  function handleChartPointerMove(event) {
    const series = state.chartSeries;
    if (series.length === 0) return;
    const rect = el.tempChart.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const geo = getChartGeometry(rect.width, rect.height);
    if (x < geo.pad.left - 8 || x > geo.pad.left + geo.plotW + 8) {
      state.hoveredIndex = -1;
      renderChart();
      return;
    }
    const ratio = (x - geo.pad.left) / geo.plotW;
    const idx = Math.max(
      0,
      Math.min(series.length - 1, Math.round(ratio * (series.length - 1)))
    );
    if (idx !== state.hoveredIndex) {
      state.hoveredIndex = idx;
      renderChart();
    }
  }

  async function tick() {
    try {
      await Promise.all([refreshStatusAndChart(), refreshLogs()]);
    } catch (err) {
      setError(`Unable to reach server (${err.message}). Retrying...`);
    } finally {
      scheduleNextPoll();
    }
  }

  function scheduleNextPoll() {
    clearTimeout(state.pollTimer);
    const delayMs = Math.max(1500, Math.min(10000, state.samplingRate * 1000));
    state.pollTimer = setTimeout(tick, delayMs);
  }

  // Event listeners
  el.themeToggleBtn.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("pi_tempmon_theme", next);
    } catch (e) {}
    renderChart();
  });

  el.toggleMonitorBtn.addEventListener("click", async () => {
    const nextState = !state.monitoringActive;
    try {
      await fetchJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ monitoring_active: nextState }),
      });
      setMonitorBadge(nextState);
      showToast(nextState ? "Monitoring resumed" : "Monitoring paused");
      await refreshStatusAndChart();
    } catch (err) {
      showToast(`Failed to update state: ${err.message}`);
    }
  });

  // Chart window selector
  document.querySelectorAll("[data-window]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll("[data-window]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.chartWindow = Number(btn.getAttribute("data-window")) || 60;
      await refreshStatusAndChart();
    });
  });

  // Logs filter selector
  document.querySelectorAll("[data-filter]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll("[data-filter]").forEach((b) => {
        b.classList.remove("active");
        b.setAttribute("aria-selected", "false");
      });
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      state.statusFilter = btn.getAttribute("data-filter") || "ALL";
      state.offset = 0;
      await refreshLogs();
    });
  });

  // Pagination
  el.prevPageBtn.addEventListener("click", async () => {
    state.offset = Math.max(0, state.offset - PAGE_SIZE);
    await refreshLogs();
  });

  el.nextPageBtn.addEventListener("click", async () => {
    if (state.offset + PAGE_SIZE < state.totalLogs) {
      state.offset += PAGE_SIZE;
      await refreshLogs();
    }
  });

  // Threshold sync
  el.thresholdRange.addEventListener("input", () => {
    state.settingsDirty = true;
    const val = Number(el.thresholdRange.value);
    el.thresholdInput.value = val.toFixed(1);
    el.thresholdPreview.textContent = `${val.toFixed(1)}°C`;
  });

  el.thresholdInput.addEventListener("input", () => {
    state.settingsDirty = true;
    const val = Number(el.thresholdInput.value);
    if (!Number.isNaN(val)) {
      el.thresholdRange.value = String(Math.min(90, Math.max(15, val)));
      el.thresholdPreview.textContent = `${val.toFixed(1)}°C`;
    }
  });

  el.intervalSelect.addEventListener("change", () => {
    state.settingsDirty = true;
  });

  el.settingsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const threshold = Number(el.thresholdInput.value);
    const rate = Number(el.intervalSelect.value);

    if (Number.isNaN(threshold) || threshold < 1 || threshold > 120) {
      el.settingsFeedback.textContent = "Threshold must be between 1 and 120 °C.";
      el.settingsFeedback.className = "form-feedback err";
      return;
    }

    el.saveSettingsBtn.disabled = true;
    try {
      const updated = await fetchJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          alert_threshold: threshold,
          sampling_rate: rate,
        }),
      });
      state.settingsDirty = false;
      state.alertThreshold = Number(updated.alert_threshold);
      state.samplingRate = Number(updated.sampling_rate);
      syncSettingsInputs(state.alertThreshold, state.samplingRate);
      el.settingsFeedback.textContent = "Settings saved.";
      el.settingsFeedback.className = "form-feedback ok";
      showToast("Settings updated");
      await Promise.all([refreshStatusAndChart(), refreshLogs()]);
      scheduleNextPoll();
    } catch (err) {
      el.settingsFeedback.textContent = err.message;
      el.settingsFeedback.className = "form-feedback err";
    } finally {
      el.saveSettingsBtn.disabled = false;
    }
  });

  // Clear logs modal
  function openModal() {
    el.confirmModal.classList.remove("hidden");
    el.cancelClearBtn.focus();
  }

  function closeModal() {
    el.confirmModal.classList.add("hidden");
    el.clearLogsBtn.focus();
  }

  el.clearLogsBtn.addEventListener("click", openModal);
  el.cancelClearBtn.addEventListener("click", closeModal);
  el.confirmModal.addEventListener("click", (event) => {
    if (event.target === el.confirmModal) closeModal();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !el.confirmModal.classList.contains("hidden")) {
      closeModal();
    }
  });

  el.confirmClearBtn.addEventListener("click", async () => {
    el.confirmClearBtn.disabled = true;
    try {
      const result = await fetchJson("/api/logs/clear", { method: "POST" });
      state.offset = 0;
      closeModal();
      showToast(`Cleared ${result.deleted} log entries`);
      await Promise.all([refreshStatusAndChart(), refreshLogs()]);
    } catch (err) {
      showToast(`Failed to clear logs: ${err.message}`);
    } finally {
      el.confirmClearBtn.disabled = false;
    }
  });

  // Chart interactions
  el.tempChart.addEventListener("pointermove", handleChartPointerMove);
  el.tempChart.addEventListener("pointerleave", () => {
    state.hoveredIndex = -1;
    renderChart();
  });

  window.addEventListener("resize", () => {
    renderChart();
  });

  // Start initial poll
  tick();
})();
