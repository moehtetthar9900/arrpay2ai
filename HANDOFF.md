# HANDOFF — Arrpay2 Ai (technical notes for the next editor / AI assistant)

Snapshot: **2026-12-22 (round 23)**, `index.html` = 315,872 bytes, 5,007 lines, Cloudflare Pages deployment `520584cc`.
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
   - `#aiStatus`, `#aiOut`, `#nextSteps` (`#btnNsRetry`, `#btnNsEach`, `#btnNsMore`), `#btnSynthRow` (`#btnSynth`, `#btnRetryFailed`), `#frameTable`, `#consensusBox`, `#qaBox`
   - verify panel: `#verifyPanel` (frame preview `#verifyFrame`, `#mapView` → `#mapWorld` + `img.tile` + `#pinLayer` + `#mapMarker` + `#mapOverlay`, `#mapCredit`, `#mapCoord`, `#centerCoord`, `#mapMsg`, elevation, `#measure*`, search, sun/shadow, `#markerPop`)
   - compare, history, batch, crop panels
3. `<script>` — one big IIFE, `"use strict"`. Sections in order (line numbers as of this snapshot):

| Lines | Section |
|---|---|
| 793–1084 | globals: `MAX_AI=12`, `MAX_FRAMES=48`, `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER`, `RELAY_BASE="https://api.xpiki.com/v1"`, `var DICT = { en:{…}, my:{…} }` (350 keys each) |
| 1085–1146 | i18n: `framesLabel`, `t(key, vars)`, `applyLang()`, `setLang()` — `LANG` always boots as `"en"` |
| 1147–1197 | dropzone, checklist, lang switch, click-only tooltips |
| 1198–1377 | settings: `LS_KEY="geoscope.ai.v1"`, `loadSettings`, `healRelayBase`, `saveSettings`, `syncProviderFields`, `updateProviderHint`, `testApiConnection`, `fetchModels` (retries 408/429/5xx + network, 3 tries), presets/listeners |
| 1378–1641 | `handleFile`, `processImage`, `downscaleImage`, `processVideo`, `sortFrames`, `seekTo`, `captureCanvas`, `extractFrames`, `addMoreFrames`, `fmtTime`, `renderFrames`, `updateSelCount` |
| 1642–1752 | metadata + EXIF GPS parser (`renderMeta`, `readExif`, `parseExifBuffer`, `parseTiff`, `readDMS`) |
| 1753–1956 | AI analysis: `systemPrompt()`, `buildPromptText()`, `fallbackCopy`, `btnAnalyze` handler (streaming paint), next-step actions (`hideNextSteps`, `showNextSteps`, `selectSpread`, `#btnNs*`), `escapeHtml`, `renderReport()` |
| 1957–2229 | **verify frame + map engine**: `var map` (incl. `probeCache`/`probing`/`retries`), `MIN_ZOOM`/`MAX_ZOOM`, `PROBE_FROM`, `TILE_LAYERS`, `labelTileUrl`, `worldSize/lngToX/latToY/xToLng/yToLat`, **R23** `viewOffsetX`, `clampZoom`, `centerTileKey`, `resolveZoom`, `notifyMapMsg`, `checkNativeZoom`, `attachTileHandlers`, `updateVerifyFrame`, `resetMapForFile`, `initMap`, `setMarker`, `positionMarker`, `renderMap` |
| 2230–2565 | overlay & measure helpers (`applyOverlay`, `resetMeasure`, `addMeasurePointAt`, `haversineKm`, `bearingDeg`, `computeMeasure`, `updateMeasure`, `updateCenterReadout`, `setZoom`, `flyTo`, `parseCoordText`, `fitBounds`, `bindMapEvents`, `doSearch` (Nominatim), `scheduleElevation`, `fetchElevation` (Open-Meteo)) |
| 2566–2643 | sun & shadow (`sunPosition`, `compassDir`, `setSunDefaults`, `parseSunDate`, `computeSun`) |
| 2644–2804 | candidates: `extractCandidates`, `renderCandidates`, `renderPins`, `renderPinMarkers`, `hideMarkPop`, `showPlotFrame`, `showMarkPop` |
| 2805–2921 | map snapshot to canvas (`loadTile`, `drawSnapshotOverlays`, `snapshotMap(W,H,cb)`) |
| 2922–3217 | reports: `checkedItems`, `buildReportHtml`, `buildReportText`, `printReport`, `copyReportText`, `downloadReportHtml` |
| 3218–3714 | per-frame analysis, consensus (`eachSystem`, `parseJsonLoose`, `sanitizeCandidates`, `analyzeOneFrame`, `recomputeConsensus`, `renderConsensus`, `renderFrameTable`, `updateSynthRow`, `updateQaVisibility`, `buildQaContext`, `qaSystem`, `stripCandidates`, `renderQaThread`, `sendQa`, `runPerFrame`, `btnAnalyzeEach`, `btnSynth`) |
| 3715–3989 | **AI transport**: `normBase`, `isAnthropicProvider`, `anthropicEndpoint`, `anthropicModel`, `anthropicBody` (sets `stream:true` when asked), `anthropicToOpenAi`, `apiAuthHeaders`, `proxyUsable`, `proxyFetch`, `aiPost` (SSE `readStream`, `buildPayload`, `streamFallback` retry, `opts.stream`/`opts.onDelta`), `chatComplete` |
| 3990–4191 | analysis history (`HIST_KEY="arrpay2.history.v1"`) |
| 4192–4429 | multi-model compare (`runCompareModel`, `renderCompare`, …) |
| 4430–4750 | batch mode (`runBatch`, `batchProcessOne`, `buildBatchReportHtml`, CSV export) |
| 4751–4934 | crop tool |
| 4935–5007 | export + init: listeners, `loadSettings()`, `applyLang()`, `initMap()`, PWA registration |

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
  0. **Streaming (R22):** when `opts.stream` and `opts.onDelta` are given, `buildPayload()` adds `stream:true` (top level for OpenAI-compatible, via `anthropicBody(..., {stream:true})` for Anthropic). If the response is `text/event-stream` and `res.body.getReader` exists, `readStream(res)` reads it incrementally: OpenAI `choices[0].delta.content` / final `message.content`; Anthropic `content_block_delta.delta.text`, `content_block_start`, full `message`; `[DONE]` ignored; `error` events / mid-stream drops reject with `err.partial = text` and `retry=false` when text already arrived. On completion it resolves the normalised `{choices:[{message:{content}}]}` shape. If the relay answers plain JSON instead, `handleRes` takes the normal path. If it answers 400/422, or streams nothing, the error is flagged `streamFallback` and `run()` flips `streamOn=false`, rebuilds the payload and retries once without streaming — so streaming can never break an analysis.
  1. `attempt()` → direct `fetch(url)` with `apiAuthHeaders(anth, key)` (+ `Content-Type`).
  2. On **network error** (CORS block shows up as `TypeError: Failed to fetch`), if `proxyUsable()` → set `viaProxy = true`, call `proxyFetch(url, headers, payload, "POST")` → `POST /api/proxy` with `x-upstream-url` + base64 `x-upstream-headers`; `lastViaProxy = true`.
  3. `handleRes(res)` — parses JSON, maps errors to hints (`errNetFetch`, `errKeyHint`, `errAnthHint`, `errRelayHint`), retries on 408/429/529/5xx with backoff (3 tries, honours `Retry-After`, `opts.abort`, `opts.onRetry`), converts Anthropic responses with `anthropicToOpenAi`.
  4. Retries stay on the proxy once `viaProxy` is set.
- `proxyUsable()` → `#aiProxy` checked and `location.protocol` is http/https (so `file://` never tries the proxy).
- `fetchModels()` — GET `<base>/models` (Anthropic-style: strip `/messages` first), direct then proxy; fills `#aiModelSel`, auto-selects current model → `claude-sonnet-4-6` → `claude-sonnet-4-5`. **R22:** retries up to 3 attempts on network errors / 408 / 429 / 529 / 5xx with backoff (honours `Retry-After`, shows `apiFetchRetry` while waiting); 401/403/404 fail fast.
- `updateProviderHint()` — shows detected provider + final URL in `#apiProvHint`; adds `.warn` + `apiProvWarn` when a key that does not start with `sk-ant-` is routed to `api.anthropic.com` (the classic "relay key with default BASE URL" trap).
- **`healRelayBase(silent)`** — if the key is non-empty and not `sk-ant-…`, yet requests would go to `api.anthropic.com`, rewrite `#aiBase` to `RELAY_BASE` (`https://api.xpiki.com/v1`), fix model to `claude-sonnet-4-6` if needed, save, refresh hint, and (not silent) write `↪ BASE URL was api.anthropic.com but this key isn't an Anthropic key — switched to the relay …` into `#apiTestOut`. Called from `loadSettings()` (heals saved state on page open), `testApiConnection()` and `fetchModels()` (silent). Real `sk-ant-` keys are never touched.
- `#btnPresetRelay` ("xpiki relay") — sets `RELAY_BASE` + `claude-sonnet-4-6`, hides `#aiModelSel`, saves, and immediately runs `testApiConnection()`.
- `syncProviderFields()` — when base is anthropic.com or key starts `sk-ant-`, switches base/model to Anthropic defaults (`claude-sonnet-4-6`).
- `testApiConnection()` — `chatComplete(..., maxTokens 24)`; appends `· routed via site proxy` when `lastViaProxy`.

**Why the proxy exists:** the user's relay (`https://api.xpiki.com/v1`, OpenAI-compatible + `anthropic_messages`, models incl. `claude-sonnet-4-6`) answers curl fine but sends **no `Access-Control-Allow-Origin`** header, so browsers block direct calls. The Worker makes the call same-origin. Verified live: models list, chat, vision (data-URL image), Anthropic-style `/v1/messages`, and a full 12-frame analysis all return 200 through `/api/proxy`.

**Prompt contract:** `systemPrompt()` ends with the instruction to output exactly one line `CANDIDATES_JSON: [{"lat":…,"lon":…,"label":"…","confidence":"low|medium|high"}]` (or `[]`). `extractCandidates()` / `parseJsonLoose()` parse that line; `stripCandidates()` removes it for display. If the model answers `CANDIDATES_JSON: []`, the UI says "No coordinates were returned, so search the map manually." — that is expected behaviour, not an error.

---

## 3. i18n rules

- Two dictionaries inside `DICT`: `en` and `my`, **350 keys each**, must stay in parity (same keys, same `{placeholders}`).
- UI text uses `data-i18n`, `data-i18n-ph`, `data-tip` attributes or `t("key", {a:…})` in JS. `applyLang()` rewrites everything and calls `updateProviderHint()` at the end.
- `LANG` always starts as `"en"`; user toggles with `.lang-switch button[data-lang="my"|"en"]`.
- **Never name a local variable `t`** inside the script — it shadows `t()`. (Round 17 bug: `var t = times[idx]` in `extractFrames` broke frame extraction silently. R22 renamed the last two harmless locals in `renderFrames` and `parseJsonLoose`; `tests/check_static.py` now fails on any `var/let/const t =`.)

## 4. Validation before every deploy

Two scripts live in `tests/` (added R22, no dependencies beyond Python 3, Node and Chrome):

```bash
python3 tests/check_static.py          # JS syntax (node --check), i18n key + placeholder parity, data-i18n keys exist, no `t` shadowing
python3 tests/run_browser_tests.py     # 10 headless-Chrome scenarios, 67 checks, mocked fetch — see list at top of the file
python3 tests/run_browser_tests.py --only stream_openai_direct   # one scenario
```

Scenarios: `stream_openai_direct`, `stream_anthropic_proxy`, `stream_ignored_json`, `stream_400_fallback`, `stream_partial_error`, `fetch_models_retry`, `no_coords_next_steps`, `burmese_next_steps`, `heal_relay_regression`, `map_high_zoom_layout` (R23: map layout at zoom 19 — tiles/pins must stay view-relative and spread across the view; drag re-centres; no network needed for the assertions). Each builds a page from `index.html` (falls back to `geoscope.html`), seeds `localStorage` right after `<body>`, injects the mock-fetch harness before `</body>`, serves it from an in-process http server and runs Chrome `--headless=new --virtual-time-budget=25000 --dump-dom`.

Older round-16/17/19/20 harnesses (`mk_r16_test.py` …) lived in `/tmp` and are gone; their coverage is folded into the scenarios above (plus the untouched features are exercised by the live app).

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
- `/tmp` is wiped between sessions — earlier round harnesses (`mk_r16…`) are gone; the repo `tests/` scripts are the ones that survive.
- Streaming gotchas: never retry after partial text (the error carries `.partial` and `retry=false`); `streamFallback` only fires while nothing has been received; `EventSource` is not used (POST + custom headers), so `readStream` parses SSE lines itself and must handle chunk boundaries mid-line.
- **Map coordinates must stay view-relative (R23):** `#mapWorld` is always `translate(w/2, h/2)` and every child (tiles, `#pinLayer`, measure dots/line/label) is positioned at `worldPx − centrePx` (use `viewOffsetX()` for lng so the antimeridian wraps). Never put absolute world pixels into `style.left/top`: at zoom 18+ they reach 50–134 million px, Blink clamps layout coordinates at ~33.5M px, every tile piles up at the map's top-left corner and the map looks blank (exactly the R23 bug report). During drag the transform is `translate(w/2 + drag.cx − nx, h/2 + drag.cy − ny)`; `renderMap()` re-centres on pointerup.
- Esri serves a gray **“Map data not yet available”** tile (flat #cccccc, 2521 B) above each area's native max zoom (Mandalay: imagery stops at z18, topo at z16). `checkNativeZoom()` probes the centre tile (canvas pixel test), caches the result in `map.probeCache` and steps zoom back with `maxZoomNotice`; `resolveZoom()` applies the cache synchronously in `setZoom`/`flyTo`/`fitBounds`/layer change. Failed tile loads are evicted from `map.tiles` and retried twice (`attachTileHandlers`).

## 6. Change log (rounds 10 → 23)

- **R10–R16** — history, multi-model compare, crop tool, retry failed frames, HTML report, PWA, consensus, coordinate parser, batch mode + CSV, per-frame plot markers, combined batch report, coloured chips/markers, marker popup.
- **R17/18** — native Anthropic Messages API adapter, provider detection/presets/Test connection, clearer error hints; fixed frame-extraction `t` shadowing bug (only 1 frame was extracted).
- **R19** — `site/_worker.js` `/api/proxy` + client fallback (`proxyFetch`, `viaProxyAttempt`, `lastViaProxy`), **Fetch models** button + dropdown, proxy checkbox persisted in settings, default model `claude-sonnet-4-6`, `apiProvWarn` warning for relay keys pointed at `api.anthropic.com`, Worker upstream timeout 150 s → 504. Deployed `5b7b785b` → `67a0b678` → `2587124d`.
- **R20/R21 (2026-12-22)** — user still had BASE URL `https://api.anthropic.com/v1` with the relay key → `invalid x-api-key`. Added `RELAY_BASE`, `healRelayBase()` (auto-heal on load / Test / Fetch models), `#btnPresetRelay` "xpiki relay" button (fills + tests in one click), hint refresh after healing, i18n keys `apiPresetRelay`, `apiRelayHealed`, reworded `apiProvWarn`. Deployed `754f29ef`. GitHub publish + backups (public `moehtetthar9900/arrpay2ai`, private `moehtetthar9900/arrpay2ai-backup`), added `PROJECT_CONTEXT.md`.
- **R22 (2026-12-22)** — "မင်းလိုတာအကောင်းဆုံးဖြစ်အောင် ပြုပြင်တည်ဆောက်ပေးပါ": (1) **SSE streaming** for the main analysis + synthesis (`aiPost` `opts.stream`/`onDelta`, `readStream`, live report paint with `#aiOut.streaming` caret, `streamingLive` status, automatic fallback when a relay ignores/rejects/empties a stream, partial text kept on mid-stream drop); (2) **`fetchModels()` retry** on 408/429/529/5xx/network (3 tries, `Retry-After`, `apiFetchRetry` message); (3) **no-coordinates next-step row** `#nextSteps` (`#btnNsRetry`, `#btnNsEach`, `#btnNsMore` → `addMoreFrames()` + `selectSpread(MAX_AI)` then re-analyze; hidden for images), shown after an empty analysis or synthesis, hidden on new file / new run / per-frame; (4) `tests/check_static.py` + `tests/run_browser_tests.py` committed; (5) renamed last two `t` locals. i18n 349 keys each (`nsTitle`, `nsRetry`, `nsEach`, `nsMore`, `streamingLive`, `apiFetchRetry`). Tests: static PASS; 9 scenarios / 54 checks PASS. Deployed `e9ee6f27`, live 310,886 bytes sha256 `c51ae2e9…` identical to local.

- **R23 (2026-12-22)** — user sent a 70 s screen recording of the site: the satellite map went blank (dark navy) whenever they zoomed in, pins piled up at one spot and the centre readout wandered to `-85.05, 180`. Root cause: tile/pin/measure DOM nodes were placed at **absolute world pixels** (up to 134M px at z19) — past Blink's ~33.5M px layout limit every node clamps to the same spot and the `translate(w/2 − cx)` world shift pushes the stack off-screen. Fix: view-relative positioning (`viewOffsetX`, `translate(w/2, h/2)`, drag transform `w/2 + drag.cx − nx`), plus (a) **native-zoom probe** (`checkNativeZoom`/`resolveZoom`/`PROBE_FROM`, `map.probeCache`) so zooming into a spot without z19 imagery steps back to z18 with `maxZoomNotice` instead of showing Esri's gray placeholder, (b) tile `onerror` eviction + 2 retries, (c) antimeridian-aware offsets for pins/measure/popup. New test scenario `map_high_zoom_layout` (13 checks; fails 8 checks on the R22 build). i18n 350 keys each (`maxZoomNotice`). Tests: static PASS; 10 scenarios / 67 checks PASS. Deployed `520584cc`, live 315,872 bytes sha256 `e2f726ff…` identical to local. Backups: R22 snapshot kept as `arrpay2ai-2026-12-22-r22.html`.

## 7. Ideas / possible next steps

- Live verification of streaming against the real xpiki relay (the sandbox has no key) — if the relay buffers or rejects `stream:true`, the fallback already covers it; check the Network tab for `text/event-stream` to confirm it really streams.
- Let users add their own relay host to the Worker allowlist at runtime (would need a KV/config) — currently requires a code edit + redeploy.
- Optional Thai / Chinese UI dictionaries (DICT structure is ready).
- Real-video CDP test for `#btnNsMore` (add more frames → spread selection → re-analyze) — the mocked suite only covers the image path where the button is hidden.
- Replace Esri tiles if licensing requires it.
- Map: optional CSS-scaled overzoom (render z18 tiles at 2× for z19) if a sharper view is wanted where Esri has no z19; smooth animated `flyTo`; touch pinch-zoom (wheel + buttons only today).
- Worker streaming: the 150 s abort timer is cleared as soon as headers arrive, so long streams are not cut off; consider an idle-timeout if upstreams stall mid-stream.
