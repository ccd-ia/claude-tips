# html-report — component library

Copy-paste snippets. All classes are already styled in `base-template.html`, so
these work with no extra CSS. Everything is vanilla HTML/CSS/SVG — no frameworks,
no CDNs, no external requests.

---

## Export buttons (REQUIRED in every report)

Already in the template footer. Fill the three payload `<script>` blocks so the
buttons actually copy something useful:

```html
<script id="export-markdown" type="text/plain">## Findings
- [HIGH] SQL injection in auth.py:42 — parameterize the query
</script>
<script id="export-json" type="application/json">
{ "mode":"review", "findings":[ {"severity":"high","where":"auth.py:42","title":"SQL injection"} ] }
</script>
<script id="export-prompt" type="text/plain">
Fix these confirmed findings:
1. auth.py:42 — SQL injection: parameterize the query.
</script>
```

## Callouts

```html
<div class="info">ℹ️ Context the reader needs.</div>
<div class="success">✅ What passed / is healthy.</div>
<div class="warning">⚠️ Needs attention soon.</div>
<div class="error">❌ Broken / blocking.</div>
```

## Severity tag + finding (review mode)

```html
<div class="finding">
  <span class="tag high">high</span> <strong>SQL injection</strong>
  <div class="where">auth.py:42 · function login()</div>
  <p>User input is string-formatted into the query. Parameterize it.</p>
  <pre class="copy-code"><code>cur.execute("SELECT ... WHERE u=%s", (user,))</code></pre>
</div>
```
Tag classes: `crit`, `high`, `med`, `low`, `info`.

## Jump links / table of contents

```html
<nav><a href="#sec-bugs">Bugs</a> · <a href="#sec-perf">Performance</a></nav>
...
<h2 id="sec-bugs">Bugs</h2>
```

## Before / after diff block

```html
<div class="compare">
  <div class="col"><h4>Before</h4><pre><code>x = a + b  # wrong</code></pre></div>
  <div class="col"><h4>After</h4><pre><code>x = a - b  # fixed</code></pre></div>
</div>
```

## Status cards (dashboard mode)

```html
<div class="cards">
  <div class="card done"><h4>pg-data-discovery</h4><span class="status">done</span><p>profiled 12 tables</p></div>
  <div class="card partial"><h4>ml-implement</h4><span class="status">partial</span><p>2/3 models trained</p></div>
  <div class="card missing"><h4>ml-evaluate</h4><span class="status">missing</span><p>run next</p></div>
  <div class="card na"><h4>or-implement</h4><span class="status">n/a</span><p>no OR track</p></div>
</div>
```
Card classes: `done`, `partial`, `missing`, `na`.

## Collapsible (progressive disclosure)

```html
<details><summary>Request path (click to expand)</summary>
  <ol><li>Client → API gateway</li><li>Auth middleware</li><li>Handler</li></ol>
</details>
```

## Tabs (alternative samples)

```html
<div class="tabs">
  <div class="tab-btns"><button class="active">Python</button><button>SQL</button></div>
  <div class="tab-panel active"><pre><code>df.head()</code></pre></div>
  <div class="tab-panel"><pre><code>select * from t limit 5;</code></pre></div>
</div>
```

## Side-by-side comparison (research/comparison mode)

```html
<div class="compare">
  <div class="col"><h4>Approach A — MVP</h4><p>…</p><p><strong>Trade-off:</strong> fast, less general.</p></div>
  <div class="col"><h4>Approach B — General</h4><p>…</p><p><strong>Trade-off:</strong> slower, reusable.</p></div>
</div>
```

## TL;DR box (research mode)

```html
<div class="tldr"><h3>TL;DR</h3><p>One-paragraph bottom line up front.</p></div>
```

## Inline plot (analysis mode — base64, self-contained)

Generate the plot to a temp PNG, then inline it as base64 (no external file ref):

```bash
b64=$(base64 -w0 /tmp/plot.png)   # macOS: base64 -i /tmp/plot.png
```
```html
<figure class="plot">
  <img alt="label distribution over time" src="data:image/png;base64,PASTE_B64_HERE">
  <figcaption>Fig 1. Label base rate by month.</figcaption>
</figure>
```
For matplotlib you can also embed SVG directly (sharper, smaller): `fig.savefig('/tmp/p.svg')`
then paste the `<svg>…</svg>` inline.

## Vanilla bar chart (no library)

```html
<svg viewBox="0 0 320 120" width="320" height="120" role="img" aria-label="bar chart">
  <!-- one <rect> per bar; height ∝ value; label below -->
  <rect x="10"  y="40" width="40" height="70" fill="#3498db"></rect>
  <rect x="70"  y="20" width="40" height="90" fill="#3498db"></rect>
  <rect x="130" y="70" width="40" height="40" fill="#3498db"></rect>
  <line x1="0" y1="110" x2="320" y2="110" stroke="#e1e4e8"></line>
</svg>
```

## Timeline (incident / status)

```html
<table>
  <tr><th>Time</th><th>Event</th></tr>
  <tr><td>09:02</td><td>Deploy started</td></tr>
  <tr><td>09:14</td><td><span class="tag crit">crit</span> 5xx spike</td></tr>
  <tr><td>09:21</td><td>Rolled back</td></tr>
</table>
```

## Drag-and-drop board (editing interfaces — use sparingly)

Vanilla HTML5 DnD; columns are drop targets, cards are draggable. Pair with a
"copy as JSON" export reflecting the final column membership. Only when the
report is meant to be *edited* (e.g. triage), not just read.
