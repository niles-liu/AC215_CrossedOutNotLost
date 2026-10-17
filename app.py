import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="Climate Data Rescue")

_metrics = json.loads((Path(__file__).parent / "sample_metrics.json").read_text())


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/metrics")
def metrics():
    return _metrics


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Climate Data Rescue — LLM Metrics</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7"></script>
<style>
:root {
  --bg: #f8f9fa; --fg: #212529; --card: #fff; --border: #dee2e6;
  --accent: #0d6efd; --muted: #6c757d;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg: #1a1a2e; --fg: #e0e0e0; --card: #16213e; --border: #2a2a4a;
    --accent: #4dabf7; --muted: #868e96;
  }
}
:root[data-theme="dark"] {
  --bg: #1a1a2e; --fg: #e0e0e0; --card: #16213e; --border: #2a2a4a;
  --accent: #4dabf7; --muted: #868e96;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  font-family: system-ui, -apple-system, sans-serif;
  background: var(--bg); color: var(--fg);
  max-width: 960px; margin: 0 auto; padding: 16px;
}
h1 { font-size: 1.5rem; margin-bottom: 4px; }
.subtitle { color: var(--muted); font-size: 0.875rem; margin-bottom: 24px; }
.grid { display: grid; grid-template-columns: 1fr; gap: 20px; margin-bottom: 24px; }
@media (min-width: 640px) { .grid { grid-template-columns: 1fr 1fr; } }
.card {
  background: var(--card); border: 1px solid var(--border);
  border-radius: 8px; padding: 16px;
}
.card h2 { font-size: 1rem; margin-bottom: 12px; }
canvas { width: 100% !important; }
table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
th { font-weight: 600; color: var(--muted); font-size: 0.75rem; text-transform: uppercase; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
.best { font-weight: 700; color: var(--accent); }
</style>
</head>
<body>
<h1>Climate Data Rescue</h1>
<p class="subtitle">Strikethrough Detection — LLM Performance Benchmark</p>

<div class="grid">
  <div class="card"><h2>Accuracy &amp; F1 Score</h2><canvas id="f1chart"></canvas></div>
  <div class="card"><h2>Precision &amp; Recall</h2><canvas id="prchart"></canvas></div>
</div>
<div class="card" style="margin-bottom:24px">
  <h2>Latency &amp; Cost</h2>
  <canvas id="latchart" style="max-height:220px"></canvas>
</div>
<div class="card">
  <h2>All Metrics</h2>
  <div style="overflow-x:auto"><table id="tbl"></table></div>
</div>

<script>
const COLORS = ['#4dabf7','#f06595','#51cf66','#fcc419','#845ef7'];
const isDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
Chart.defaults.color = isDark ? '#adb5bd' : '#495057';
Chart.defaults.borderColor = isDark ? '#2a2a4a' : '#dee2e6';

fetch('/api/metrics').then(r => r.json()).then(data => {
  const models = data.models;
  const names = models.map(m => m.name);

  new Chart(document.getElementById('f1chart'), {
    type: 'bar',
    data: {
      labels: names,
      datasets: [
        {label: 'Accuracy', data: models.map(m => m.accuracy), backgroundColor: COLORS[0]},
        {label: 'F1 Score', data: models.map(m => m.f1_score), backgroundColor: COLORS[1]}
      ]
    },
    options: {responsive: true, scales: {y: {min: 0, max: 1}},
      plugins: {legend: {position: 'bottom'}}}
  });

  new Chart(document.getElementById('prchart'), {
    type: 'bar',
    data: {
      labels: names,
      datasets: [
        {label: 'Precision', data: models.map(m => m.precision), backgroundColor: COLORS[2]},
        {label: 'Recall', data: models.map(m => m.recall), backgroundColor: COLORS[3]}
      ]
    },
    options: {responsive: true, scales: {y: {min: 0, max: 1}},
      plugins: {legend: {position: 'bottom'}}}
  });

  new Chart(document.getElementById('latchart'), {
    type: 'bar',
    data: {
      labels: names,
      datasets: [
        {label: 'Latency (ms)', data: models.map(m => m.latency_ms),
         backgroundColor: COLORS[4], yAxisID: 'y'},
        {label: 'Cost / 1k pages ($)', data: models.map(m => m.cost_per_1k_pages),
         backgroundColor: COLORS[0], yAxisID: 'y1'}
      ]
    },
    options: {responsive: true,
      scales: {
        y:  {position: 'left',  title: {display: true, text: 'Latency (ms)'}},
        y1: {position: 'right', title: {display: true, text: 'Cost ($)'}, grid: {drawOnChartArea: false}}
      },
      plugins: {legend: {position: 'bottom'}}}
  });

  // Table
  const cols = ['name','accuracy','f1_score','precision','recall','latency_ms','cost_per_1k_pages'];
  const headers = ['Model','Accuracy','F1','Precision','Recall','Latency (ms)','Cost/1k ($)'];
  const bests = {};
  cols.slice(1).forEach(c => {
    const vals = models.map(m => m[c]);
    if (c === 'latency_ms' || c === 'cost_per_1k_pages')
      bests[c] = Math.min(...vals);
    else
      bests[c] = Math.max(...vals);
  });
  let html = '<thead><tr>' + headers.map(h => '<th>' + h + '</th>').join('') + '</tr></thead><tbody>';
  models.forEach(m => {
    html += '<tr>';
    cols.forEach((c, i) => {
      const v = m[c];
      const cls = i > 0 ? ' class="num' + (v === bests[c] ? ' best' : '') + '"' : '';
      html += '<td' + cls + '>' + (typeof v === 'number' && i > 0 ? v.toLocaleString() : v) + '</td>';
    });
    html += '</tr>';
  });
  html += '</tbody>';
  document.getElementById('tbl').innerHTML = html;
});
</script>
</body>
</html>"""
