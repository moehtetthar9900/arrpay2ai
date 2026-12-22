# HANDOFF — Arrpay2 Ai (technical notes for the next editor / AI assistant)

Snapshot: **2026-12-22 (round 25)**, `index.html` = 374,592 bytes, 5,827 lines, Cloudflare Pages deployment `bfa8d540`.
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
| 867–1194 | globals: `MAX_AI=12`, `MAX_FRAMES=48`, `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER`, `RELAY_BASE="https://api.xpiki.com/v1"`, `var DICT = { en:{…}, my:{…} }` (**399 keys each**) |
| 1195–1250 | i18n: `framesLabel`, `t(key, vars)`, `applyLang()`, `setLang()` — `LANG` always boots as `"en"` |
| 1251–1306 | dropzone, checklist, lang switch, click-only tooltips |
| 1307–1486 | settings: `LS_KEY="geoscope.ai.v1"`, `loadSettings`, `healRelayBase`, `saveSettings`, `syncProviderFields`, `updateProviderHint`, `testApiConnection`, `fetchModels` (retries 408/429/5xx + network, 3 tries), presets/listeners |
| 1487–1747 | `handleFile`, `processImage`, `downscaleImage`, `processVideo` (R25: calls `readVideoMeta`), `sortFrames`, `seekTo`, `captureCanvas`, `extractFrames`, `addMoreFrames`, `fmtTime`, `renderFrames`, `updateSelCount` |
| 1748–1993 | metadata + parsers: `renderMeta` (R25: GPS source EXIF/XMP/video, no-GPS hint), `readExif` (R25: EXIF + XMP merge), `parseExifBuffer`, `parseTiff` (R25: DateTimeOriginal/DateTime), `parseXmpDms`, `parseXmpGps`, `readVideoMeta` (R25: ISO-6709 `©xyz`/`com.apple.quicktime.location.ISO6709` + creationdate), `readDMS` |
| 1994–2208 | AI analysis: `systemPrompt()` (R25 rule: Field check exists), `buildPromptText()` (R25: `gpsSource`, `captureDate`), `fallbackCopy`, `btnAnalyze` handler (streaming paint), next-step actions (`hideNextSteps`, `showNextSteps`, `selectSpread`, `#btnNs*`), `escapeHtml`, `renderReport()` |
| 2209–2522 | **verify frame + map engine**: `var map` (incl. `tileZoom`/`overzoom`/`probeCache`/`probing`/`retries`), `MIN_ZOOM=3`/`MAX_ZOOM=21`/`MAX_OVERZOOM=2`, `PROBE_FROM`, `TILE_LAYERS`, `labelTileUrl`, `worldSize/lngToX/latToY/xToLng/yToLat`, `viewOffsetX`, `clampZoom`, `centerTileKey`, **R24** `fmtCoord` (6 dp), `fmtDms`, `fmtDmsPair`, `nativeTileZoom`, `resolveZoom`, `updateZoomBadge`, `notifyMapMsg`, `checkNativeZoom` (overzoom note), `attachTileHandlers`, `updateVerifyFrame`, `resetMapForFile`, `initMap`, `setMarker`, `positionMarker`, `renderMap` (R24: tile zoom = max(native, z−2), CSS-upscaled ×2/×4, credit notes upscale) |
| 2523–2917 | overlay & measure: `applyOverlay`, `resetMeasure`, `addMeasurePointAt`, `haversineKm`, `bearingDeg`, `computeMeasure` (R24: 3-dp km / 0.1 m, bearing 0.1°), `updateMeasure`, `updateCenterReadout` (R24: 6 dp + `#centerDms`), `setZoom(z, anchorX, anchorY)` (R24: anchor-preserving), `flyTo`, `parseCoordText`, `fitBounds`, `bindMapEvents` (R24: wheel/dblclick anchored zoom, keyboard pan/±, readout 6 dp), `doSearch` (R25: `/api/geo?type=search` first, Nominatim fallback), `scheduleElevation`, `fetchElevation` |
| 2918–2995 | sun & shadow (`sunPosition`, `compassDir`, `setSunDefaults`, `parseSunDate`, `computeSun` — R24: 0.1° output) |
| 2996–3156 | candidates: `extractCandidates`, `renderCandidates` (R24: 6 dp chips), `renderPins` (6 dp), `renderPinMarkers`, `hideMarkPop`, `showPlotFrame`, `showMarkPop` |
| 3157–3274 | map snapshot to canvas (`loadTile`, `drawSnapshotOverlays`, `snapshotMap(W,H,cb)`) |
| 3275–3570 | reports: `checkedItems`, `buildReportHtml`, `buildReportText`, `printReport`, `copyReportText`, `downloadReportHtml` |
| 3571–3992 | per-frame analysis, consensus, Q&A (`eachSystem`, `parseJsonLoose`, `sanitizeCandidates`, `analyzeOneFrame`, `recomputeConsensus`, `renderConsensus`, `renderFrameTable`, `updateSynthRow`, `updateQaVisibility`, `buildQaContext`, `qaSystem`, `stripCandidates`, `renderQaThread`, `sendQa`, `btnSynth`, `btnRetryFailed`) |
| 3993–4290 | **R25 field check**: `geoQuery`, `geoReverse`, `geoWiki`, `geoPoi`, `geoPlaceText`, `metersPerPixel`, `snapshotAround(lat,lon,z,W,H,labels,cb)` (north-up Esri imagery + crosshair + scale bar + m/px), `extractJsonAfter`, `stripFieldJson`, `fieldSystem`, `renderFieldChecks`, `runFieldCheck` (+ `#btnFieldCheck`/`#btnFieldClear`) |
| 4291–4455 | **R25 detail reading**: `unsharpCanvas`, `makeDetailCrops` (4 overlapping quadrants, 2× + sharpen), `detailSystem`, `renderDetailPass`, `runDetailPass` (+ `#btnDetailPass`/`#btnDetailClear`) |
| 4456–4531 | `runPerFrame`, `btnAnalyzeEach` stop/start handler |
| 4532–4805 | **AI transport**: `normBase`, `isAnthropicProvider`, `anthropicEndpoint`, `anthropicModel`, `anthropicBody` (sets `stream:true` when asked), `anthropicToOpenAi`, `apiAuthHeaders`, `proxyUsable`, `proxyFetch`, `aiPost` (SSE `readStream`, `buildPayload`, `streamFallback` retry, `opts.stream`/`opts.onDelta`), `chatComplete` |
| 4806–5007 | analysis history (`HIST_KEY="arrpay2.history.v1"`) |
| 5008–5245 | multi-model compare (`runCompareModel`, `renderCompare`, …) |
| 5246–5566 | batch mode (`runBatch`, `batchProcessOne`, `buildBatchReportHtml`, CSV export) |
| 5567–5750 | crop tool |
| 5751–5827 | export + init: listeners, `loadSettings()`, `applyLang()`, `initMap()`, PWA registration |

### `site/_worker.js`
Cloudflare Pages advanced-mode Worker (ESM `export default { async fetch(request, env) }`):
- `/api/proxy` — GET/POST only (OPTIONS → 204). Checks `Origin` (falls back to `Referer` when absent) against `ALLOWED_ORIGINS` + `ALLOWED_ORIGIN_SUFFIXES`; reads `x-upstream-url` (https only) and validates hostname against `ALLOWED_HOSTS` + `ALLOWED_SUFFIXES`; decodes `x-upstream-headers` (base64 JSON) into forwarded headers (strips host/cookie/origin/referer/content-length); forwards body; upstream fetch has a 150 s `AbortController` → 504 JSON; returns upstream status/body with `Content-Type` + `Cache-Control: no-store`; errors are JSON `{error:{message,type:"proxy_error"}}` (400/403/405/502/504).
- **`/api/geo` (R25)** — GET only, same origin/referer check (`requestAllowed`) → 403 otherwise. `type=reverse&lat&lon` (Nominatim reverse, `accept-language=my,en`, returns `{displayName,name,category,type,address:{village,town,city,county,state,postcode,country,countryCode}}`); `type=search&q[&lat&lon]` (Nominatim search, optional ±1.5° viewbox bias, `{items:[{name,displayName,category,type,lat,lon}]}`); `type=wiki&lat&lon&r` (Wikipedia geosearch + extracts, `en` then `my`, radius clamped 500–10000 m, `{items:[{title,lang,distM,extract,url}]}`); `type=poi&lat&lon&r` (Overpass `nwr(around:R,lat,lon)["name"]; out center tags 80;`, radius clamped 200–5000 m, tries `overpass-api.de` → `overpass.kumi.systems` → `maps.mail.ru` → `overpass.private.coffee` with 9 s timeout each, returns `{items:[{name,nameEn,category,distM,lat,lon}],source}` or `{items:[],error:"overpass_unavailable"}` with HTTP 200 so the client degrades). Every upstream call sends `User-Agent: Arrpay2Ai-GeoCheck/1.0 (https://www.moehtetthar.cv)`; timeouts 9–12 s; JSON `Cache-Control: no-store`.
- Everything else → `env.ASSETS.fetch(request)`.
- To support a new AI provider, add its host to `ALLOWED_HOSTS` (or a suffix to `ALLOWED_SUFFIXES`).
- Verified live 2026-12-22: reverse at Pyin Oo Lwin returns Burmese address (`ပြင်ဦးလွင်, …`), wiki returns `Battle of Maymyo` etc., poi returns ~35 named features within 1.5 km, search with map-centre bias works, missing Referer → 403.

### `site/sw.js`
Offline app shell. **Only handles GET** same-origin requests, and **skips `/api/*` entirely** (R25 — `/api/geo` lookups must never be cached). Navigations are network-first; static assets cache-first. Bump `CACHE` (`arrpay2-shell-v2`) if shell assets change in a breaking way.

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

**Prompt contract:** `systemPrompt()` ends with the instruction to output exactly one line `CANDIDATES_JSON: [{"lat":…,"lon":…,"label":"…","confidence":"low|medium|high"}]` (or `[]`). R24 asks for the exact spot to 5–6 decimals (up to 4 nearby candidates). R25 replaced the old “you cannot browse maps” rule with: a Field check will pull satellite imagery + reverse geocoding + Wikipedia + OSM features, so list concrete things to verify. Field check expects a final `FIELD_JSON: {consistent, matchScore, evidence[], mismatches[], refined{lat,lon,label}|null, confidence, summary}` line; detail reading expects `DETAIL_JSON: {readable, signs[], plates[], landmarks[], clothing[], otherClues[], note}`. `extractCandidates()` / `parseJsonLoose()` parse that line; `stripCandidates()` removes it for display. If the model answers `CANDIDATES_JSON: []`, the UI says "No coordinates were returned, so search the map manually." — that is expected behaviour, not an error.

---

## 3. i18n rules

- Two dictionaries inside `DICT`: `en` and `my`, **399 keys each**, must stay in parity (same keys, same `{placeholders}`).
- UI text uses `data-i18n`, `data-i18n-ph`, `data-tip` attributes or `t("key", {a:…})` in JS. `applyLang()` rewrites everything and calls `updateProviderHint()` at the end.
- `LANG` always starts as `"en"`; user toggles with `.lang-switch button[data-lang="my"|"en"]`.
- **Never name a local variable `t`** inside the script — it shadows `t()`. (Round 17 bug: `var t = times[idx]` in `extractFrames` broke frame extraction silently. R22 renamed the last two harmless locals in `renderFrames` and `parseJsonLoose`; `tests/check_static.py` now fails on any `var/let/const t =`.)

## 4. Validation before every deploy

Two scripts live in `tests/` (added R22, no dependencies beyond Python 3, Node and Chrome):

```bash
python3 tests/check_static.py          # JS syntax (node --check), i18n parity, data-i18n keys, no `t` shadowing, worker syntax + /api/geo contract
python3 tests/run_browser_tests.py     # 13 headless-Chrome scenarios, 105 checks, mocked fetch — see list at top of the file
python3 tests/run_browser_tests.py --only stream_openai_direct   # one scenario
```

Scenarios: `stream_openai_direct`, `stream_anthropic_proxy`, `stream_ignored_json`, `stream_400_fallback`, `stream_partial_error`, `fetch_models_retry`, `no_coords_next_steps`, `burmese_next_steps`, `heal_relay_regression`, `map_high_zoom_layout`, `map_zoom_precision` (R24: 6-dp + DMS readout, Zoom badge, keyboard pan/+, double-click zoom, ×2/×4 overzoom, 512 px tiles), `field_check_pipeline` (R25: `/api/geo` reverse/wiki/poi requests, field request text + ≥3 images, verdict card, refined apply, detail pass 4 crops + card), `xmp_gps_metadata` (R25: splices an XMP APP1 segment into a real JPEG → GPS `(XMP)` + date + map jump). `map_zoom_precision` and the satellite part of `field_check_pipeline` need real network (Esri tiles); the rest is mocked. Each builds a page from `index.html` (falls back to `geoscope.html`), seeds `localStorage` right after `<body>`, injects the mock-fetch harness before `</body>`, serves it from an in-process http server and runs Chrome `--headless=new --virtual-time-budget=25000 --dump-dom`.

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
- **Overzoom (R24):** `MAX_ZOOM=21`, `MAX_OVERZOOM=2`. `renderMap()` computes `tz = max(nativeTileZoom(z), z−2)` and draws `256·2^(z−tz)` px tiles (×2/×4 CSS upscale) from the same tile keys; `checkNativeZoom()` on a blank probe tile steps `map.zoom` back via `resolveZoom()` and shows `overzoomNote` when `overzoom>1`. Tile keys include the tile zoom (`layer:tz/x/y`), so overzoomed tiles never collide with real ones.
- **Service worker + `/api/geo` (R25):** `sw.js` now returns early for any `/api/*` GET — otherwise geo lookups would be cached cache-first and return stale places forever.
- **Field check needs the worker for POI:** Nominatim reverse and Wikipedia geosearch also work direct (CORS `*`) as fallback, but Overpass POI lookup only works through `/api/geo?type=poi` (browser CORS on Overpass endpoints is unreliable). Free Overpass mirrors are flaky from some networks — the worker tries 4 in order and the client degrades to "no nearby features".
- Esri serves a gray **“Map data not yet available”** tile (flat #cccccc, 2521 B) above each area's native max zoom (Mandalay: imagery stops at z18, topo at z16). `checkNativeZoom()` probes the centre tile (canvas pixel test), caches the result in `map.probeCache` and steps zoom back with `maxZoomNotice`; `resolveZoom()` applies the cache synchronously in `setZoom`/`flyTo`/`fitBounds`/layer change. Failed tile loads are evicted from `map.tiles` and retried twice (`attachTileHandlers`).

## 6. Change log (rounds 10 → 25)

- **R10–R16** — history, multi-model compare, crop tool, retry failed frames, HTML report, PWA, consensus, coordinate parser, batch mode + CSV, per-frame plot markers, combined batch report, coloured chips/markers, marker popup.
- **R17/18** — native Anthropic Messages API adapter, provider detection/presets/Test connection, clearer error hints; fixed frame-extraction `t` shadowing bug (only 1 frame was extracted).
- **R19** — `site/_worker.js` `/api/proxy` + client fallback (`proxyFetch`, `viaProxyAttempt`, `lastViaProxy`), **Fetch models** button + dropdown, proxy checkbox persisted in settings, default model `claude-sonnet-4-6`, `apiProvWarn` warning for relay keys pointed at `api.anthropic.com`, Worker upstream timeout 150 s → 504. Deployed `5b7b785b` → `67a0b678` → `2587124d`.
- **R20/R21 (2026-12-22)** — user still had BASE URL `https://api.anthropic.com/v1` with the relay key → `invalid x-api-key`. Added `RELAY_BASE`, `healRelayBase()` (auto-heal on load / Test / Fetch models), `#btnPresetRelay` "xpiki relay" button (fills + tests in one click), hint refresh after healing, i18n keys `apiPresetRelay`, `apiRelayHealed`, reworded `apiProvWarn`. Deployed `754f29ef`. GitHub publish + backups (public `moehtetthar9900/arrpay2ai`, private `moehtetthar9900/arrpay2ai-backup`), added `PROJECT_CONTEXT.md`.
- **R22 (2026-12-22)** — "မင်းလိုတာအကောင်းဆုံးဖြစ်အောင် ပြုပြင်တည်ဆောက်ပေးပါ": (1) **SSE streaming** for the main analysis + synthesis (`aiPost` `opts.stream`/`onDelta`, `readStream`, live report paint with `#aiOut.streaming` caret, `streamingLive` status, automatic fallback when a relay ignores/rejects/empties a stream, partial text kept on mid-stream drop); (2) **`fetchModels()` retry** on 408/429/529/5xx/network (3 tries, `Retry-After`, `apiFetchRetry` message); (3) **no-coordinates next-step row** `#nextSteps` (`#btnNsRetry`, `#btnNsEach`, `#btnNsMore` → `addMoreFrames()` + `selectSpread(MAX_AI)` then re-analyze; hidden for images), shown after an empty analysis or synthesis, hidden on new file / new run / per-frame; (4) `tests/check_static.py` + `tests/run_browser_tests.py` committed; (5) renamed last two `t` locals. i18n 349 keys each (`nsTitle`, `nsRetry`, `nsEach`, `nsMore`, `streamingLive`, `apiFetchRetry`). Tests: static PASS; 9 scenarios / 54 checks PASS. Deployed `e9ee6f27`, live 310,886 bytes sha256 `c51ae2e9…` identical to local.

- **R23 (2026-12-22)** — user sent a 70 s screen recording of the site: the satellite map went blank (dark navy) whenever they zoomed in, pins piled up at one spot and the centre readout wandered to `-85.05, 180`. Root cause: tile/pin/measure DOM nodes were placed at **absolute world pixels** (up to 134M px at z19) — past Blink's ~33.5M px layout limit every node clamps to the same spot and the `translate(w/2 − cx)` world shift pushes the stack off-screen. Fix: view-relative positioning (`viewOffsetX`, `translate(w/2, h/2)`, drag transform `w/2 + drag.cx − nx`), plus (a) **native-zoom probe** (`checkNativeZoom`/`resolveZoom`/`PROBE_FROM`, `map.probeCache`) so zooming into a spot without z19 imagery steps back to z18 with `maxZoomNotice` instead of showing Esri's gray placeholder, (b) tile `onerror` eviction + 2 retries, (c) antimeridian-aware offsets for pins/measure/popup. New test scenario `map_high_zoom_layout` (13 checks; fails 8 checks on the R22 build). i18n 350 keys each (`maxZoomNotice`). Tests: static PASS; 10 scenarios / 67 checks PASS. Deployed `520584cc`, live 315,872 bytes sha256 `e2f726ff…` identical to local. Backups: R22 snapshot kept as `arrpay2ai-2026-12-22-r22.html`.

- **R24 (2026-12-22)** — "ဇူးမ် လို့မသုံးဘဲ Zoom လို့ပဲ သုံးပေးပါ … အသေးစိတ်ကအစ … တိကျနိုင်အောင်": (1) all Burmese UI says **Zoom** (no `ဇူးမ်` left; `mpZoom`, `overzoomNote`); (2) **overzoom** — `MAX_ZOOM=21`, `MAX_OVERZOOM=2`, tiles up to 2 zoom levels below display zoom drawn CSS-upscaled ×2/×4 with `#mapZoomLvl` badge (`Zoom 19 · ×2`), credit `· upscaled ×2`, `overzoomNote` notice; (3) **anchor-preserving zoom** — `setZoom(z, anchorX, anchorY)` keeps the geo point under the cursor fixed for wheel + double-click (Shift = out); (4) **keyboard** — `#mapView tabindex=0`, arrows pan 48 px (12 with Shift), `+`/`=`/`-` zoom; (5) centre **crosshair** `#mapCross`, **DMS** readout `#centerDms`; (6) **6-decimal coordinates** everywhere (`fmtCoord`, chips, pins, consensus, popups, reports, JSON); (7) precision: measure 3-dp km / 0.1 m, bearing 0.1°, sun azimuth/shadow 0.1°, elevation 0.1 m + ft, measure JSON 4 dp; (8) prompt: exact spot to 5–6 decimals, up to 4 nearby candidates. i18n 350 keys. Tests: `map_zoom_precision` (11 checks). Not deployed separately — shipped together with R25.
- **R25 (2026-12-22)** — user screenshot of the AI's "ကန့်သတ်ချက်များ" (limitations) + `Map2.mov`: (a) no EXIF GPS, (b) 576×1024 frames too small to read signs/plates/landmarks, (c) scene only inside a flower farm — no roads/infrastructure, (d) person/clothing/basket clues too weak, (e) **AI cannot browse the internet, map database or satellite imagery to cross-check candidate farms**. Built features that attack each:
  - **Field check** (`#btnFieldCheck`, `#fieldWrap`, `runFieldCheck`): for up to 3 candidates, fetches reverse geocode + nearby Wikipedia + nearby named OSM features via new worker `/api/geo`, composes two north-up Esri satellite snapshots (`snapshotAround` z13 context 512×384 + z18 detail 512×512, red/white crosshair, round scale bar, `m/px`, north-up label), sends all of it plus 1–2 selected frames and the previous analysis to the vision model with `fieldSystem()`, parses `FIELD_JSON`, renders a verdict card (`Consistent/Mismatch/Uncertain · score/100`, place/wiki/POI/satellite facts, evidence ✓ / mismatches ✕ lists, "Use refined spot" button that adds the refined coordinates as a candidate and flies there). Stored in `state.fieldChecks`, exported in JSON.
  - **Detail reading** (`#btnDetailPass`, `#detailWrap`, `runDetailPass`): splits the active frame into 4 overlapping quadrants (56 % side), enlarges each 2× with high-quality smoothing + unsharp mask (`unsharpCanvas`, amount 0.55), sends them with `detailSystem()` → `DETAIL_JSON` card (signs/text/script/where/confidence, plates, landmarks, clothing, other clues). Targets limitation (b).
  - **Metadata** (limitation a): `parseTiff` now also reads IFD0 `DateTime` + ExifIFD `DateTimeOriginal`; `parseXmpGps` reads XMP `GPSLatitude/GPSLongitude/DateTimeOriginal` (JPEG APP1 XMP or raw XML); `readVideoMeta` scans head+tail 1 MB of MP4/MOV for ISO-6709 `©xyz` / `com.apple.quicktime.location.ISO6709` and `creationdate`/`creation_time`; `renderMeta` shows `GPS (EXIF|XMP|video metadata)` and a no-GPS hint pointing to map + Field check.
  - **Prompt**: replaced "You cannot browse the internet or satellite imagery" with the Field-check contract; `tipAI` updated in both languages.
  - **Worker**: `/api/geo` (reverse | search | wiki | poi) + `requestAllowed`; `sw.js` skips `/api/*`, `CACHE` → `arrpay2-shell-v2`; `doSearch()` now tries `/api/geo?type=search` (with map-centre viewbox bias) before Nominatim.
  - i18n 399 keys each. Tests: static PASS (incl. worker syntax + contract); 13 scenarios / 105 checks PASS. Deployed `bfa8d540`; live `www.moehtetthar.cv` + `arrpay2ai.pages.dev` 374,592 bytes sha256 `ceea5ccd…` = local. R23 build kept as `backup/arrpay2ai-2026-12-22-r23.html`.

## 7. Ideas / possible next steps

- Live verification of streaming against the real xpiki relay (the sandbox has no key) — if the relay buffers or rejects `stream:true`, the fallback already covers it; check the Network tab for `text/event-stream` to confirm it really streams.
- Let users add their own relay host to the Worker allowlist at runtime (would need a KV/config) — currently requires a code edit + redeploy.
- Optional Thai / Chinese UI dictionaries (DICT structure is ready).
- Real-video CDP test for `#btnNsMore` (add more frames → spread selection → re-analyze) — the mocked suite only covers the image path where the button is hidden.
- Replace Esri tiles if licensing requires it.
- Map: touch pinch-zoom (wheel + double-click + keyboard + buttons today); smooth animated `flyTo`; optional second imagery source (e.g. Sentinel-2 / Mapbox) where Esri has no z19.
- Field check: let the user pick which candidates to check (currently best 3), and cache `FIELD_JSON` per candidate in history entries; optional street-level/360 imagery if a free source is found.
- Overpass free mirrors are flaky — a cached KV or a single reliable mirror would make nearby-feature lookup deterministic.
- Worker streaming: the 150 s abort timer is cleared as soon as headers arrive, so long streams are not cut off; consider an idle-timeout if upstreams stall mid-stream.
