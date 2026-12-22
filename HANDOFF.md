# HANDOFF — Arrpay2 Ai (technical notes for the next editor / AI assistant)

Snapshot: **2026-12-22**, `index.html` = 299,819 bytes, 4,641 lines, Cloudflare Pages deployment `754f29ef`.
Live: https://www.moehtetthar.cv · Source of truth in this repo: `index.html` (the deploy copy is `site/index.html`, byte-identical).

> **Golden rule:** the app is ONE file. Edit `index.html`, run the checks below, copy to `site/index.html`, deploy. `site/_worker.js` is the only other hand-written code.
> **Full story (user preferences, provider/proxy debugging history, round-by-round log, test playbook): see `PROJECT_CONTEXT.md`.**

---

## 1. File map

### `index.html`
1. `<head>` — meta, OG/Twitter tags, JSON-LD, manifest, icons, inline `<style>` (glassmorphism, CSS vars, responsive).
2. `<body>` — header (logo, lang switch, install/offline pill), dropzone, workbench panels:
   - checklist (`#chkList`), frames grid (`#framesGrid`), frame actions (`#btnMoreFrames`, `#btnAnalyze`, `#btnAnalyzeEach`, `#btnCompare`, `#btnHistory`, `#btnExport`, `#btnPrint`, `#btnHtml`, `#btnCopyReport`)
   - `<details class="settings">` — API settings (`#aiBase`, `#aiModel`, `#aiKey`, `#aiCompare`, `.api-tools` with `#btnPresetOai`, `#btnPresetAnth`, `#btnTestApi`, `#btnFetchModels`, `#aiModelSel`, `#apiTestOut`; `#apiProvHint`; `.api-hint`; `#aiProxy`)
   - `#aiStatus`, `#aiOut`, `#btnSynthRow` (`#btnSynth`, `#btnRetryFailed`), `#frameTable`, `#consensusBox`, `#qaBox`
   - verify panel: `#verifyPanel` (frame preview `#verifyImg`/`#verifyFrame`, map `#map` + `#pinLayer` + tiles, `#centerCoord`, elevation, `#measure*`, search, sun/shadow, `#markerPop`)
   - compare, history, batch, crop panels
3. `<script>` — one big IIFE, `"use strict"`. Sections in order (line numbers as of this snapshot):

| Lines | Section |
|---|---|
| 782–795 | globals: `MAX_AI=12`, `MAX_FRAMES=48`, `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER`, `RELAY_BASE="https://api.xpiki.com/v1"`, `var DICT = { en:{…}, my:{…} }` |
| 1060–1119 | i18n: `framesLabel`, `t(key, vars)`, `applyLang()`, `setLang()` — `LANG` always boots as `"en"` |
| 1120–1175 | dropzone, checklist, lang switch, click-only tooltips |
| 1176–1322 | settings: `LS_KEY="geoscope.ai.v1"`, `loadSettings`, `healRelayBase`, `saveSettings`, `syncProviderFields`, `updateProviderHint`, `testApiConnection`, `fetchModels`, presets/listeners |
| 1323–1523 | `handleFile`, `processImage`, `downscaleImage`, `processVideo`, `sortFrames`, `seekTo`, `captureCanvas`, `extractFrames`, `fmtTime`, `renderFrames`, `updateSelCount` |
| 1524–1683 | metadata + EXIF GPS parser (`renderMeta`, `readExif`, `parseExifBuffer`, `parseTiff`, `readDMS`) |
| 1684–1831 | AI analysis: `systemPrompt()`, `buildPromptText()`, `renderReport()` (markdown-ish → HTML) |
| 1832–1991 | map engine: tile layers (`TILES`), `renderMap`, `setMarker`, measure (`haversineKm`, `bearingDeg`, `computeMeasure`), `parseCoordText`, `fitBounds`, `doSearch` (Nominatim), `fetchElevation` (Open-Meteo) |
| 1992–2325 | overlay & measure helpers (`applyOverlay`, `updateMeasure`, `flyTo`, `bindMapEvents`, …) |
| 2326–2403 | sun & shadow (`sunPosition`, `computeSun`) |
| 2404–2563 | candidate extraction/rendering, pins, plot-marker popup (`showMarkPop`, `showPlotFrame`) |
| 2564–2681 | map snapshot to canvas (`snapshotMap`) |
| 2682–2977 | reports: `buildReportHtml`, `buildReportText`, `printReport`, `copyReportText`, `downloadReportHtml` |
| 2978–3457 | per-frame analysis, consensus (`recomputeConsensus`, `renderConsensus`, `renderFrameTable`, `plotPerFrameOnMap`), Q&A (`sendQa`, `renderQaThread`), `runPerFrame` |
| 3458–3626 | **AI transport**: `normBase`, `isAnthropicProvider`, `anthropicEndpoint`, `anthropicModel`, `anthropicBody`, `anthropicToOpenAi`, `apiAuthHeaders`, `proxyUsable`, `proxyFetch`, `aiPost`, `chatComplete` |
| 3627–3827 | analysis history (`HIST_KEY="arrpay2.history.v1"`) |
| 3828–4064 | multi-model compare (`runCompareModel`, `renderCompare`, …) |
| 4065–4384 | batch mode (`runBatch`, `batchProcessOne`, `buildBatchReportHtml`, CSV export) |
| 4385–4568 | crop tool |
| 4569–4641 | export + init: listeners, `loadSettings()`, `applyLang()`, `initMap()`, PWA registration |

### `site/_worker.js`
Cloudflare Pages advanced-mode Worker (ESM `export default { async fetch(request, env) }`):
- `/api/proxy` — GET/POST only (OPTIONS → 204). Checks `Origin` (falls back to `Referer` when absent) against `ALLOWED_ORIGINS` + `ALLOWED_ORIGIN_SUFFIXES`; reads `x-upstream-url` (https only) and validates hostname against `ALLOWED_HOSTS` + `ALLOWED_SUFFIXES`; decodes `x-upstream-headers` (base64 JSON) into forwarded headers (strips host/cookie/origin/referer/content-length); forwards body; upstream fetch has a 150 s `AbortController` → 504 JSON; returns upstream status/body with `Content-Type` + `Cache-Control: no-store`; errors are JSON `{error:{message,type:"proxy_error"}}` (400/403/405/502/504).
- Everything else → `env.ASSETS.fetch(request)`.
- To support a new AI provider, add its host to `ALLOWED_HOSTS` (or a suffix to `ALLOWED_SUFFIXES`).

### `site/sw.js`
Offline app shell. **Only handles GET** same-origin requests (so `POST /api/proxy` passes straight through). Navigations are network-first; static assets cache-first. Bump `CACHE` (`arrpay2-shell-v1`) if shell assets change in a breaking way.

---

## 2. AI provider logic (the subtle part)

Settings object in `localStorage["geoscope.ai.v1"]`: `{ base, model, key, compare, proxy }` (defaults: base `https://api.openai.com/v1`, model `gpt-4o`, proxy `true`).

- `normBase(b)` — trims and strips trailing `/`.
- `isAnthropicProvider(base, key, model)` → true when: base contains `anthropic.com`, **or** key starts with `sk-ant-`, **or** base is empty/default OpenAI **and** model starts with `claude`.
- `anthropicEndpoint(base)` → `…/v1/messages`; `anthropicModel(model)` → maps empty/`claude` to `claude-sonnet-4-6`.
- `anthropicBody(body, model, opts)` — moves `system` to top level, converts `image_url` data URLs to `{type:"image", source:{type:"base64", media_type, data}}`, merges consecutive same-role messages, `max_tokens = opts.maxTokens || 4096`.
- `aiPost(base, key, body, opts)` — the single transport used by every feature (`chatComplete` wraps it). Flow:
  1. `attempt()` → direct `fetch(url)` with `apiAuthHeaders(anth, key)` (+ `Content-Type`).
  2. On **network error** (CORS block shows up as `TypeError: Failed to fetch`), if `proxyUsable()` → set `viaProxy = true`, call `proxyFetch(url, headers, payload, "POST")` → `POST /api/proxy` with `x-upstream-url` + base64 `x-upstream-headers`; `lastViaProxy = true`.
  3. `handleRes(res)` — parses JSON, maps errors to hints (`errNetFetch`, `errKeyHint`, `errAnthHint`, `errRelayHint`), retries on 408/429/529/5xx with backoff (3 tries, honours `Retry-After`, `opts.abort`, `opts.onRetry`), converts Anthropic responses with `anthropicToOpenAi`.
  4. Retries stay on the proxy once `viaProxy` is set.
- `proxyUsable()` → `#aiProxy` checked and `location.protocol` is http/https (so `file://` never tries the proxy).
- `fetchModels()` — GET `<base>/models` (Anthropic-style: strip `/messages` first), direct then proxy; fills `#aiModelSel`, auto-selects current model → `claude-sonnet-4-6` → `claude-sonnet-4-5`.
- `updateProviderHint()` — shows detected provider + final URL in `#apiProvHint`; adds `.warn` + `apiProvWarn` when a key that does not start with `sk-ant-` is routed to `api.anthropic.com` (the classic "relay key with default BASE URL" trap).
- **`healRelayBase(silent)`** — if the key is non-empty and not `sk-ant-…`, yet requests would go to `api.anthropic.com`, rewrite `#aiBase` to `RELAY_BASE` (`https://api.xpiki.com/v1`), fix model to `claude-sonnet-4-6` if needed, save, refresh hint, and (not silent) write `↪ BASE URL was api.anthropic.com but this key isn't an Anthropic key — switched to the relay …` into `#apiTestOut`. Called from `loadSettings()` (heals saved state on page open), `testApiConnection()` and `fetchModels()` (silent). Real `sk-ant-` keys are never touched.
- `#btnPresetRelay` ("xpiki relay") — sets `RELAY_BASE` + `claude-sonnet-4-6`, hides `#aiModelSel`, saves, and immediately runs `testApiConnection()`.
- `syncProviderFields()` — when base is anthropic.com or key starts `sk-ant-`, switches base/model to Anthropic defaults (`claude-sonnet-4-6`).
- `testApiConnection()` — `chatComplete(..., maxTokens 24)`; appends `· routed via site proxy` when `lastViaProxy`.

**Why the proxy exists:** the user's relay (`https://api.xpiki.com/v1`, OpenAI-compatible + `anthropic_messages`, models incl. `claude-sonnet-4-6`) answers curl fine but sends **no `Access-Control-Allow-Origin`** header, so browsers block direct calls. The Worker makes the call same-origin. Verified live: models list, chat, vision (data-URL image), Anthropic-style `/v1/messages`, and a full 12-frame analysis all return 200 through `/api/proxy`.

**Prompt contract:** `systemPrompt()` ends with the instruction to output exactly one line `CANDIDATES_JSON: [{"lat":…,"lon":…,"label":"…","confidence":"low|medium|high"}]` (or `[]`). `extractCandidates()` / `parseJsonLoose()` parse that line; `stripCandidates()` removes it for display. If the model answers `CANDIDATES_JSON: []`, the UI says "No coordinates were returned, so search the map manually." — that is expected behaviour, not an error.

---

## 3. i18n rules

- Two dictionaries inside `DICT`: `en` and `my`, **342 keys each**, must stay in parity (same keys, same `{placeholders}`).
- UI text uses `data-i18n`, `data-i18n-ph`, `data-tip` attributes or `t("key", {a:…})` in JS. `applyLang()` rewrites everything and calls `updateProviderHint()` at the end.
- `LANG` always starts as `"en"`; user toggles with `.lang-switch button[data-lang="my"|"en"]`.
- **Never name a local variable `t`** inside the script — it shadows `t()`. (Round 17 bug: `var t = times[idx]` in `extractFrames` broke frame extraction silently.)

## 4. Validation before every deploy

```bash
# 1. JS syntax
python3 - <<'EOF'
import io,re
s=io.open("index.html",encoding="utf-8").read()
main=max(re.findall(r"<script[^>]*>(.*?)</script>",s,re.S),key=len)
io.open("/tmp/main.js","w",encoding="utf-8").write(main)
EOF
node --check /tmp/main.js

# 2. i18n parity + placeholder parity + usage  (see pattern in HANDOFF history; DICT block starts at "var DICT = {" and ends at the first "\n  };")
#    - extract keys from the en/my blocks, compare key sets and {a} placeholders
#    - ensure every new key is used via t("key") / data-i18n / data-tip / data-i18n-ph
```

**Regression tests** (kept in the original workspace, recreate if lost):
- `mk_r16_test.py` — batch mode, batch report, chips/dots, compare consensus.
- `mk_r17_test.py` — Anthropic native adapter, auto-routing, relay mode, 401/403 hints, network failure, Burmese switch.
- `mk_r19_test.py` — CORS failure → `/api/proxy` fallback, `fetchModels`, proxy toggle off, proxy 502 retry, Anthropic-style via relay proxy, full analyze via proxy, settings persistence, relay-key warning.

Pattern: a Python script injects a `<script>` harness before `</body>`, replaces `window.fetch` with a mock, drives the real UI by clicking buttons, writes results into `<div id="TAG">`, then:

```bash
python3 -m http.server 8899 --bind 127.0.0.1 --directory /tmp   # run in background (must be http:, not file:)
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --no-sandbox \
  --user-data-dir=/tmp/chrome_test --virtual-time-budget=60000 --dump-dom http://127.0.0.1:8899/test.html > dom.html
# then regex out <div id="TAG">…</div>
```

For real video tests, `--virtual-time-budget` is not enough — use a real-time CDP driver (Node 22 built-in WebSocket, Chrome `--remote-debugging-port`, `Runtime.evaluate` with `awaitPromise:true`, `DOM.setFileInputFiles` for uploads, `Page.captureScreenshot` with `clip` for screenshots).

Worker tests: `wrangler pages dev ./site --port 8788` then curl `/api/proxy` (models GET, chat POST, vision POST, bad origin → 403, bad host → 403, http upstream → 400, PUT → 405).

## 5. Gotchas learned the hard way

- `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER` must be declared near the top (before the settings block runs) — `var` hoisting made them `undefined` and crashed init once.
- Harnesses that mock `URL.createObjectURL` must only intercept json/csv/html blobs; `window.open` stub must return `{document:{open,write,close}}`.
- `site/index.html` must be re-copied from `index.html` before every deploy; verify live with `cmp` and check markers with `grep`.
- Background servers inside a Bash tool call must be started with `run_in_background` (a `(cmd &)` subshell dies when the call returns).
- The service worker only intercepts GET, so POST `/api/proxy` is unaffected.
- Sandbox curl to Cloudflare edge can flake (`status=000`, connect time 0) — retry before blaming the site.
- Don't put API keys or Cloudflare tokens in the repo; the AI key lives only in the user's browser `localStorage`.
- The user's relay key is not `sk-ant-`; if saved settings ever point it at `api.anthropic.com`, `healRelayBase()` now fixes it on load — but if you add a new settings flow, call it (or keep using `loadSettings`/`testApiConnection`/`fetchModels`).
- `/tmp` is wiped between sessions — harness scripts from earlier rounds may be gone; recreate them from the pattern in `PROJECT_CONTEXT.md` Part H.

## 6. Change log (rounds 10 → 19)

- **R10–R16** — history, multi-model compare, crop tool, retry failed frames, HTML report, PWA, consensus, coordinate parser, batch mode + CSV, per-frame plot markers, combined batch report, coloured chips/markers, marker popup.
- **R17/18** — native Anthropic Messages API adapter, provider detection/presets/Test connection, clearer error hints; fixed frame-extraction `t` shadowing bug (only 1 frame was extracted).
- **R19** — `site/_worker.js` `/api/proxy` + client fallback (`proxyFetch`, `viaProxyAttempt`, `lastViaProxy`), **Fetch models** button + dropdown, proxy checkbox persisted in settings, default model `claude-sonnet-4-6`, `apiProvWarn` warning for relay keys pointed at `api.anthropic.com`, Worker upstream timeout 150 s → 504. Deployed `5b7b785b` → `67a0b678` → `2587124d`.
- **R20 (2026-12-22)** — user still had BASE URL `https://api.anthropic.com/v1` with the relay key → `invalid x-api-key`. Added `RELAY_BASE`, `healRelayBase()` (auto-heal on load / Test / Fetch models), `#btnPresetRelay` "xpiki relay" button (fills + tests in one click), hint refresh after healing, i18n keys `apiPresetRelay`, `apiRelayHealed`, reworded `apiProvWarn`. Deployed `754f29ef`. GitHub publish + backups (public `moehtetthar9900/arrpay2ai`, private `moehtetthar9900/arrpay2ai-backup`), added `PROJECT_CONTEXT.md`.

## 7. Ideas / possible next steps

- Retry button inside `fetchModels()` on transient failure (aiPost already retries; fetchModels currently doesn't).
- Let users add their own relay host to the Worker allowlist at runtime (would need a KV/config) — currently requires a code edit + redeploy.
- Streaming responses (SSE) for long analyses — Worker already streams `resp.body`, client would need incremental parsing.
- Optional Thai / Chinese UI dictionaries (DICT structure is ready).
- Replace Esri tiles if licensing requires it.
