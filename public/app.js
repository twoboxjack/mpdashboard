/* ── GTM Intelligence Dashboard ── */

let pollTimer = null;
let themesChart = null;
let attributionChart = null;
let allQuotes = [];
let allCalls = [];

const CHART_COLORS = [
  '#a371f7', '#58a6ff', '#3fb950', '#fb8f44', '#f85149',
  '#39d353', '#e3b341', '#d2a8ff', '#79c0ff', '#56d364',
];

// ── Init ─────────────────────────────────────────────────────────────────────

window.addEventListener('DOMContentLoaded', () => {
  loadInsights();
  loadCalls();
  pollStatus();
});

// ── Status Polling ────────────────────────────────────────────────────────────

async function pollStatus() {
  try {
    const status = await fetchJSON('/api/status');
    renderStatus(status);

    const running = ['syncing', 'analyzing', 'aggregating'].includes(status.state);
    if (running) {
      if (!pollTimer) pollTimer = setInterval(pollStatus, 2000);
    } else {
      clearInterval(pollTimer);
      pollTimer = null;

      if (status.state === 'complete') {
        await loadInsights();
        await loadCalls();
      }
    }
  } catch (e) {
    console.warn('Status poll failed:', e);
  }
}

function renderStatus(status) {
  const banner = document.getElementById('status-banner');
  const progressBar = document.getElementById('progress-bar');
  const progressFill = document.getElementById('progress-fill');
  const btnSync = document.getElementById('btn-sync');
  const btnAnalyze = document.getElementById('btn-analyze');

  const running = ['syncing', 'analyzing', 'aggregating'].includes(status.state);
  btnSync.disabled = running;
  btnAnalyze.disabled = running;

  if (status.state === 'idle' || !status.state) {
    banner.style.display = 'none';
    progressBar.style.display = 'none';
    return;
  }

  banner.style.display = 'block';

  let cls = 'running';
  if (status.state === 'complete') cls = 'success';
  if (status.state === 'error') cls = 'error';

  const spinnerHTML = running ? '<div class="spinner"></div>' : '';
  const errorNote = status.error ? `<span style="opacity:.7;margin-left:8px">${status.error}</span>` : '';

  banner.innerHTML = `
    <div class="status-banner-inner ${cls}">
      ${spinnerHTML}
      <span>${status.message || status.state}${errorNote}</span>
    </div>`;

  if (running && status.total > 0) {
    progressBar.style.display = 'block';
    const pct = Math.round((status.progress / status.total) * 100);
    progressFill.style.width = pct + '%';
  } else {
    progressBar.style.display = 'none';
  }
}

// ── Actions ───────────────────────────────────────────────────────────────────

async function startSync() {
  const maxCount = prompt('How many calls to sync? (max 500)', '200');
  if (!maxCount) return;
  try {
    await postJSON('/api/sync', { max_count: parseInt(maxCount) || 200 });
    pollTimer = setInterval(pollStatus, 2000);
  } catch (e) {
    alert('Sync error: ' + (e.detail || e.message));
  }
}

async function startAnalysis() {
  const force = confirm('Re-analyze all calls (including cached)?\n\nClick OK to force re-analysis, Cancel to skip already-analyzed calls.');
  try {
    await postJSON('/api/analyze', { force });
    pollTimer = setInterval(pollStatus, 2000);
  } catch (e) {
    alert('Analysis error: ' + (e.detail || e.message));
  }
}

// ── Load Insights ─────────────────────────────────────────────────────────────

async function loadInsights() {
  try {
    const data = await fetchJSON('/api/insights');
    renderDashboard(data);
  } catch (e) {
    if (e.status === 404) {
      document.getElementById('empty-state').style.display = 'block';
      document.getElementById('dashboard').style.display = 'none';
    }
  }
}

async function loadCalls() {
  try {
    const data = await fetchJSON('/api/transcripts');
    allCalls = data.transcripts || [];
    renderCallsTable(allCalls);
  } catch (e) {
    // Silently ignore
  }
}

// ── Render Dashboard ──────────────────────────────────────────────────────────

function renderDashboard(data) {
  document.getElementById('empty-state').style.display = 'none';
  document.getElementById('dashboard').style.display = 'block';

  const meta = data.meta || {};
  const insights = data.insights || {};

  // Summary cards
  document.getElementById('stat-calls').textContent = meta.total_calls || 0;
  document.getElementById('stat-themes').textContent = (insights.themes || []).length;
  document.getElementById('stat-pains').textContent = (insights.pain_points || []).length;
  document.getElementById('stat-quotes').textContent = (insights.featured_quotes || []).length;

  const start = formatDate(meta.date_range_start);
  const end   = formatDate(meta.date_range_end);
  document.getElementById('stat-dates').textContent =
    (start && end) ? `${start} – ${end}` : (start || '—');

  if (meta.analyzed_at) {
    document.getElementById('last-updated').textContent =
      'Updated ' + timeAgo(meta.analyzed_at);
  }

  // Synthesis
  document.getElementById('synthesis-text').textContent =
    insights.synthesis || 'No synthesis available.';

  // Themes chart
  renderThemesChart(insights.themes || []);

  // Pains
  renderInsightList('pains-list', insights.pain_points || [], 'pains-count', 'red');

  // JTBD
  renderInsightList('jtbd-list', insights.jobs_to_be_done || [], 'jtbd-count', 'green');

  // Attribution
  renderAttribution(insights.attribution_sources || []);

  // Tools
  renderToolTags('tools-list', insights.current_tools || [], 'tools-count');

  // Competitors
  renderInsightList('competitors-list', insights.competitors || [], 'competitors-count', 'orange');

  // Quotes
  allQuotes = insights.featured_quotes || [];
  renderQuotes(allQuotes);

  document.getElementById('quotes-count-badge').textContent =
    allQuotes.length + ' quotes';
}

function renderThemesChart(themes) {
  const topThemes = themes.slice(0, 10);
  const labels = topThemes.map(t => t.label);
  const data = topThemes.map(t => t.count);
  const colors = labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]);

  document.getElementById('themes-count').textContent = themes.length + ' themes';

  if (themesChart) themesChart.destroy();

  const ctx = document.getElementById('themes-chart').getContext('2d');
  themesChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{
        data,
        backgroundColor: colors.map(c => c + '33'),
        borderColor: colors,
        borderWidth: 1.5,
        borderRadius: 5,
      }],
    },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => ` ${ctx.raw} call${ctx.raw !== 1 ? 's' : ''}`,
          },
        },
      },
      scales: {
        x: {
          grid: { color: 'rgba(255,255,255,.05)' },
          ticks: { color: '#7d8590', font: { size: 11 } },
        },
        y: {
          grid: { display: false },
          ticks: {
            color: '#e6edf3',
            font: { size: 12 },
            callback(val, idx) {
              const label = labels[idx];
              return label.length > 30 ? label.slice(0, 30) + '…' : label;
            },
          },
        },
      },
    },
  });
}

function renderInsightList(containerId, items, badgeId, colorKey) {
  const container = document.getElementById(containerId);
  const badge = document.getElementById(badgeId);
  if (badge) badge.textContent = items.length;

  const maxCount = items[0]?.count || 1;

  const colorMap = {
    red: ['var(--red-bg)', 'rgba(248,81,73,.3)', 'var(--red)'],
    green: ['var(--green-bg)', 'rgba(63,185,80,.3)', 'var(--green)'],
    orange: ['var(--orange-bg)', 'rgba(251,143,68,.3)', 'var(--orange)'],
    default: ['var(--purple-bg)', 'rgba(163,113,247,.3)', 'var(--purple)'],
  };
  const [bg, border, color] = colorMap[colorKey] || colorMap.default;

  container.innerHTML = items.slice(0, 12).map(item => {
    const pct = Math.round((item.count / maxCount) * 100);
    const examples = (item.examples || []).slice(0, 2).map(e =>
      `<span>"${escapeHTML(e)}"</span>`
    ).join(' · ');

    return `
      <div class="insight-item">
        <div class="insight-label">
          ${escapeHTML(item.label)}
          ${examples ? `<div class="insight-examples">${examples}</div>` : ''}
        </div>
        <div class="insight-count">
          <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px">
            <span class="count-badge" style="background:${bg};border-color:${border};color:${color}">
              ${item.count} call${item.count !== 1 ? 's' : ''}
            </span>
            <div class="count-bar">
              <div class="count-bar-fill" style="width:${pct}%"></div>
            </div>
          </div>
        </div>
      </div>`;
  }).join('');
}

function renderToolTags(containerId, items, badgeId) {
  const container = document.getElementById(containerId);
  const badge = document.getElementById(badgeId);
  if (badge) badge.textContent = items.length;

  container.innerHTML = items.slice(0, 30).map(item => `
    <span class="tag">
      ${escapeHTML(item.label)}
      <span class="tag-count">${item.count}</span>
    </span>`
  ).join('');
}

function renderAttribution(sources) {
  const emptyEl = document.getElementById('attribution-empty');
  const wrapEl = document.getElementById('attribution-wrap');

  if (!sources || sources.length === 0) {
    emptyEl.style.display = 'block';
    wrapEl.style.display = 'none';
    return;
  }

  emptyEl.style.display = 'none';
  wrapEl.style.display = 'block';

  const topSources = sources.slice(0, 8);
  const labels = topSources.map(s => s.source);
  const values = topSources.map(s => s.count);
  const colors = labels.map((_, i) => CHART_COLORS[i % CHART_COLORS.length]);

  if (attributionChart) attributionChart.destroy();

  const ctx = document.getElementById('attribution-chart').getContext('2d');
  attributionChart = new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels,
      datasets: [{
        data: values,
        backgroundColor: colors.map(c => c + '99'),
        borderColor: colors,
        borderWidth: 1.5,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '60%',
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: ctx => ` ${ctx.label}: ${ctx.raw} call${ctx.raw !== 1 ? 's' : ''}`,
          },
        },
      },
    },
  });

  const legend = document.getElementById('attribution-legend');
  legend.innerHTML = topSources.map((s, i) => `
    <div class="attribution-item">
      <span class="attribution-dot" style="background:${colors[i]}"></span>
      <span class="attribution-source">${escapeHTML(s.source)}</span>
      <span class="attribution-pct">${Math.round(s.percentage)}% · ${s.count} call${s.count !== 1 ? 's' : ''}</span>
    </div>`
  ).join('');
}

function renderQuotes(quotes) {
  const grid = document.getElementById('quotes-grid');
  const emptyEl = document.getElementById('quotes-empty');

  if (!quotes || quotes.length === 0) {
    grid.innerHTML = '';
    emptyEl.style.display = 'block';
    return;
  }

  emptyEl.style.display = 'none';
  grid.innerHTML = quotes.map(q => `
    <div class="quote-card" data-text="${escapeAttr(q.text)}" data-context="${escapeAttr(q.context || '')}">
      <div class="quote-mark">"</div>
      <div class="quote-text">${escapeHTML(q.text)}</div>
      ${q.context ? `<div class="quote-context">${escapeHTML(q.context)}</div>` : ''}
      <div class="quote-attribution">
        <span class="quote-speaker">— ${escapeHTML(q.speaker || 'Unknown')}</span>
        <span class="quote-call">${escapeHTML(q.call_title || '')}${q.call_date ? ' · ' + formatDate(q.call_date) : ''}</span>
      </div>
    </div>`
  ).join('');
}

function filterQuotes() {
  const query = document.getElementById('quote-search').value.toLowerCase().trim();
  if (!query) {
    renderQuotes(allQuotes);
    return;
  }
  const filtered = allQuotes.filter(q =>
    (q.text || '').toLowerCase().includes(query) ||
    (q.speaker || '').toLowerCase().includes(query) ||
    (q.context || '').toLowerCase().includes(query) ||
    (q.call_title || '').toLowerCase().includes(query)
  );
  renderQuotes(filtered);

  const emptyEl = document.getElementById('quotes-empty');
  if (filtered.length === 0) {
    emptyEl.style.display = 'block';
    emptyEl.querySelector('p').textContent = `No quotes match "${query}".`;
  }
}

function renderCallsTable(calls) {
  const tbody = document.getElementById('calls-tbody');
  const badge = document.getElementById('calls-count-badge');
  if (badge) badge.textContent = calls.length + ' calls';

  tbody.innerHTML = calls.map(call => `
    <tr onclick="openCallModal('${escapeAttr(call.id)}')">
      <td class="call-title-cell">
        <div class="call-title-text" title="${escapeAttr(call.title || '')}">${escapeHTML(call.title || 'Untitled')}</div>
      </td>
      <td class="call-date-cell">${formatDate(call.date) || '—'}</td>
      <td><span class="count-pill pill-themes">${call.themes_count || 0}</span></td>
      <td><span class="count-pill pill-pains">${call.pains_count || 0}</span></td>
      <td><span class="count-pill pill-quotes">${call.quotes_count || 0}</span></td>
    </tr>`
  ).join('');
}

// ── Call Detail Modal ─────────────────────────────────────────────────────────

async function openCallModal(callId) {
  try {
    const data = await fetchJSON(`/api/transcript/${callId}`);
    renderModal(data);
    document.getElementById('call-modal').style.display = 'flex';
  } catch (e) {
    alert('Could not load call details.');
  }
}

function renderModal(data) {
  const insights = data.insights || {};

  document.getElementById('modal-title').textContent = data.title || 'Untitled Call';

  const parts = [];
  if (data.date_str) parts.push(formatDate(data.date_str));
  if (data.duration) parts.push(formatDuration(data.duration));
  document.getElementById('modal-meta').textContent = parts.join(' · ');

  let html = '';

  const sections = [
    { title: 'Themes', items: insights.themes, type: 'tags', color: '#58a6ff' },
    { title: 'Pain Points', items: insights.pain_points, type: 'tags', color: '#f85149' },
    { title: 'Jobs to be Done', items: insights.jobs_to_be_done, type: 'tags', color: '#3fb950' },
    { title: 'Current Tools', items: insights.current_tools, type: 'tags', color: '#39d353' },
    { title: 'Competitors Mentioned', items: insights.competitors_mentioned, type: 'tags', color: '#fb8f44' },
  ];

  if (insights.how_found_us) {
    html += `
      <div>
        <p class="modal-section-title">How They Found Us</p>
        <span class="modal-tag" style="background:var(--purple-bg);border-color:rgba(163,113,247,.3);color:var(--purple)">${escapeHTML(insights.how_found_us)}</span>
      </div>`;
  }

  for (const section of sections) {
    const items = section.items || [];
    if (!items.length) continue;
    html += `
      <div>
        <p class="modal-section-title">${section.title}</p>
        <div class="modal-tags">
          ${items.map(item => `<span class="modal-tag">${escapeHTML(item)}</span>`).join('')}
        </div>
      </div>`;
  }

  const quotes = insights.key_quotes || [];
  if (quotes.length) {
    html += `
      <div>
        <p class="modal-section-title">Key Quotes</p>
        <div class="modal-quotes">
          ${quotes.map(q => `
            <div class="modal-quote">
              <div class="modal-quote-text">"${escapeHTML(q.text)}"</div>
              <div class="modal-quote-speaker">— ${escapeHTML(q.speaker || 'Unknown')}</div>
            </div>`).join('')}
        </div>
      </div>`;
  }

  document.getElementById('modal-body').innerHTML = html;
}

function closeModal(event) {
  if (!event || event.target.classList.contains('modal-overlay') || event.currentTarget?.classList.contains('modal-close')) {
    document.getElementById('call-modal').style.display = 'none';
  }
}

// ── Utilities ─────────────────────────────────────────────────────────────────

async function fetchJSON(url) {
  const res = await fetch(url);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const e = new Error(err.detail || res.statusText);
    e.status = res.status;
    e.detail = err.detail;
    throw e;
  }
  return res.json();
}

async function postJSON(url, params = {}) {
  const qs = new URLSearchParams(params).toString();
  const fullUrl = qs ? `${url}?${qs}` : url;
  const res = await fetch(fullUrl, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const e = new Error(err.detail || res.statusText);
    e.status = res.status;
    e.detail = err.detail;
    throw e;
  }
  return res.json();
}

function escapeHTML(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function escapeAttr(str) {
  if (!str) return '';
  return String(str).replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function formatDate(dateStr) {
  if (!dateStr || dateStr === 'Unknown') return '';
  try {
    const d = new Date(dateStr);
    if (isNaN(d)) return dateStr;
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  } catch {
    return dateStr;
  }
}

function formatDuration(seconds) {
  if (!seconds) return '';
  const m = Math.floor(seconds / 60);
  return m + ' min';
}

function timeAgo(isoStr) {
  try {
    const diff = (Date.now() - new Date(isoStr + 'Z').getTime()) / 1000;
    if (diff < 60) return 'just now';
    if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
    if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
    return Math.floor(diff / 86400) + 'd ago';
  } catch {
    return '';
  }
}
