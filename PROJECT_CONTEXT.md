# PROJECT_CONTEXT — Arrpay2 Ai: full project + conversation context

> Written **2026-12-22** for whoever picks this project up next (human or AI). Read this first, then `HANDOFF.md` for the code map.
> Snapshot: `index.html` = **299,819 bytes / 4,641 lines**, Cloudflare Pages deployment **754f29ef**, live at https://www.moehtetthar.cv.

---

## PART A — The user and how to work with them

- **Language:** Burmese (Myanmar). Writes in Burmese, often casually ("သူငယ်ချင်း" = friend). Reply in Burmese, warm and direct. Keep technical identifiers (BASE URL, MODEL, file names, commands) in English.
- **Style of requests:** short, outcome-focused ("မရပါဘူး" = it doesn't work; "ဆက်လုပ်ပေးနော်" = keep going; "အကုန်လုပ်ပေးနော်" = do everything). They want the whole job finished end-to-end, not a plan. When something fails, they send a screenshot and expect you to diagnose and fix it, then tell them exactly what to click/type.
- **Design taste:** wants it to look like a professional designer built it — glassmorphism, **lavender / periwinkle / peach** palette, soft shadows, pill buttons, rounded cards. Not "AI-generated looking". The site is named **Arrpay2 Ai** (they chose the name).
- **UI preferences they asked for explicitly:**
  - English UI by default on every visit; a top **EN / မြန်မာ** toggle.
  - Explanations appear **only on click** of a small "i" icon next to the related control (never hover, never always-visible).
  - A web logo/favicon instead of a big black globe in the header.
- **Infrastructure habits:** Cloudflare Pages project `arrpay2ai`; custom domain **https://www.moehtetthar.cv** (www CNAME → `arrpay2ai.pages.dev`). They gave the Cloudflare API token in chat (rotate it — see Part K). GitHub account: **moehtetthar9900**; pattern: public main repo + private `-backup` repo.
- **AI provider they actually use:** a third-party relay bought from a Chinese reseller — **`https://api.xpiki.com/v1`**, key prefix `sk-qZOa…` (NOT an `sk-ant-` key), models incl. `claude-sonnet-4-6`, `claude-opus-4-6/4-7/4-8/5`, `claude-sonnet-5`, `claude-haiku-4-5`, `claude-fable-5…` (12 models total). Backup URL printed on the seller's page: `https://api.aiplus.cyou/claude-gw` (path not verified — returns 404 on OPTIONS).
- **Their test video:** `/Users/software/Downloads/Air-Force-One-fdown.net.mp4` (6.3 MB, 0:19, 1280×720, a hand-held recording of a monitor showing FPV drone footage over a village; has a "PDF" shield overlay; no EXIF GPS).

---

## PART B — What the project is

**Arrpay2 Ai** is a local-first, **single-file** web app that estimates where a video or photo was taken.

Flow: upload file → extract frames (video) / downscale (image) → read metadata + EXIF GPS → send selected frames to a vision model (user-configured) → parse `CANDIDATES_JSON` candidates → verify on a satellite map with pins, per-frame plot markers, distance/bearing measure, coordinate parser, sun & shadow calculator, elevation, place search → produce printable/HTML/JSON/CSV reports; also batch mode, multi-model compare, follow-up Q&A, history, crop tool.

Everything runs in the browser; the only external traffic is map tiles (Esri / OSM), Nominatim search, Open-Meteo elevation, and the AI endpoint the user configures (through the site's own Worker proxy when the provider blocks browser CORS).

### Live / repos

| Item | Value |
|---|---|
| Live site | https://www.moehtetthar.cv (also `arrpay2ai.pages.dev`) |
| Cloudflare Pages project | `arrpay2ai`, branch `main`, advanced mode because of `site/_worker.js` |
| Public repo | https://github.com/moehtetthar9900/arrpay2ai — `index.html`, `site/`, `backup/`, `README.md`, `HANDOFF.md`, `PROJECT_CONTEXT.md` |
| Private backup repo | https://github.com/moehtetthar9900/arrpay2ai-backup — `snapshot/` (html + site dir + zip) + restore notes |
| Local workspace | `/Users/software/WorkBuddy AI/spaces/2026_12_17_17-08-07/` — `geoscope.html` (working source), `site/` (deploy dir), `backup/` (dated html + zip) |
| Latest deployment | `754f29ef` (2026-12-22), live `index.html` = 299,819 bytes, byte-identical to local |

> Source file is called `geoscope.html` in the workspace and `index.html` in the repo/site. They are always byte-identical copies of the same file. **Edit one, then copy to the other two.**

---

## PART C — Feature inventory (with the DOM ids you'll need)

**Header:** brand logo, `#btnInstall`/offline pill (PWA), `.lang-switch button[data-lang="en"|"my"]`, `#btnHistory` with count.

**Upload:** `#dropzone`, `#fileInput` (hidden), accepts image/* and video/* (mp4, mov, webm, mkv, m4v). Drop or click.

**Workbench (shown after a file loads):**
- Checklist `#chkList` (steps tick off as they complete).
- Frames: `#framesGrid .frame` (canvas thumbnails + time label `.t`, click to select, checkbox per frame), `#selCount`, `#btnMoreFrames` (adds more frames up to `MAX_FRAMES=48`), `MAX_AI=12` frames sent by default in one analysis.
- Actions row: `#btnAnalyze` (analyze selected frames in one request), `#btnAnalyzeEach` (frame-by-frame → table + consensus), `#btnCompare` (multi-model compare), `#btnHistory`, `#btnExport` (JSON), `#btnPrint` (PDF report), `#btnHtml` (download HTML report), `#btnCopyReport` (copy text), `#btnBatchReport` (batch combined report).
- **API settings** `<details class="settings">`:
  - `#aiBase` (BASE URL), `#aiModel` (MODEL), `#aiKey` (password), `#aiCompare` (comma-separated models)
  - `.api-tools`: `#btnPresetOai` (OpenAI), `#btnPresetAnth` (Claude (Anthropic)), `#btnPresetRelay` (**xpiki relay** → `https://api.xpiki.com/v1` + `claude-sonnet-4-6`, then auto-runs Test connection), `#btnTestApi`, `#btnFetchModels`, `<select id="aiModelSel">` (hidden until models are fetched), `#apiTestOut` (status text, `.ok` / `.err`)
  - `#apiProvHint` (`.api-prov`, `.anth` when Anthropic, `.warn` when a non-`sk-ant-` key is aimed at `api.anthropic.com`)
  - `.api-hint` (help text), `#aiProxy` checkbox (default **checked**, persisted as `proxy` in settings; label explains nothing is stored)
- `#aiStatus`, `#aiOut` (rendered markdown-ish report; `.on` when visible), `#candRow` (candidate chips `.chip.c0…c5`, click to fly to candidate)
- `#btnSynthRow`: `#btnSynth` (synthesize final report from per-frame results), `#btnRetryFailed` (retry failed frames)
- `#frameTable` (per-frame results: `.ft-dot.cN`, `.ft-cand`, row per frame, click to show frame), `#consensusBox` (clustered consensus with radius `#clusterKm` default 25 km), `#qaBox` (follow-up Q&A thread `#qaThread`, input `#qaInput`, `#btnQaSend`)
- **Verify panel** `#verifyPanel`: frame preview (`#verifyImg`, `#verifyFrame`, opacity slider `#ovOpacity`), map (`#map`, `#pinLayer` with `.pin-wrap` markers, `.pin-wrap.plot` per-frame plot markers, tile layers `#tiles` + `#tileLabels`, `#centerCoord`, `#zoomBtns`), place search `#mapSearch` + `#btnSearch`, elevation readout, measure tools (`#btnMeasure`, `#measureInfo`), coordinate jump `#coordInput` + `#btnCoordGo`, sun/shadow (`#sunDate`, `#btnSun`, `#sunElev`, `#sunAz`, `#sunShadow`, `#sunRatio`), Google Maps / OSM open buttons, `#markerPop` popup (`#mpZoom`, `#mpFrame`, `#mpClose`, `.mp-title`, `.mp-sum`, `.mp-img`) with `showMarkPop(mi)` / `showPlotFrame(fi)`.
- **Compare panel** (multi-model results, consensus across models, "use this result").
- **History panel** (`HIST_KEY = "arrpay2.history.v1"`, max 20 entries, restore/delete/export/import).
- **Batch panel**: `#batchInput`, `#batchList` rows, `#btnBatchRun`, `#btnBatchReport`, `#batchBar`, CSV export via `#btnExport` when batch active.
- **Crop tool**: crop box on the active frame → new frame (`cropToCanvas`).

**Reports:** `buildReportHtml(mapSnap, autoPrint)` (printable, embeds a canvas map snapshot via `snapshotMap`), `buildReportText()`, `printReport()`, `copyReportText()`, `downloadReportHtml()`; batch: `buildBatchReportHtml(autoPrint)` + `printBatchReport()`. Export: JSON (`#btnExport`) and CSV (`csvCell`, batch rows).

**PWA:** `site/site.webmanifest`, `site/sw.js` (cache `arrpay2-shell-v1`, **GET only**, navigation network-first, static cache-first), icons `favicon.svg`, `favicon-32.png`, `apple-touch-icon.png`, `icon-512.png`, `og-image.png`; `404.html`; `_headers` (nosniff, referrer policy, SAMEORIGIN, permissions-policy; cache rules for png/svg/sw.js/js).

---

## PART D — Code architecture (`index.html`)

Single `<script>` IIFE, `"use strict"`. Section index (line numbers for the 2026-12-22 snapshot; search for the `/* ---------- … ---------- */` banner if lines shift):

| Lines | Section / key functions |
|---|---|
| 782–795 | globals `MAX_AI=12`, `MAX_FRAMES=48`, `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER`, `RELAY_BASE="https://api.xpiki.com/v1"`, `var DICT = { en:{…}, my:{…} }` |
| 1060–1118 | i18n: `framesLabel(n)`, `t(key, vars)`, `applyLang()`, `setLang(lang)` — `LANG` always boots `"en"` |
| 1120–1175 | dropzone, checklist, language switch, click-only tooltips (`.info` button with `data-tip` → `.tip` shown on click) |
| 1176–1322 | **settings**: `LS_KEY="geoscope.ai.v1"`, `loadSettings()`, `healRelayBase(silent)`, `saveSettings()`, `syncProviderFields()`, `updateProviderHint()`, `testApiConnection()`, `fetchModels()` + listeners/presets; `loadSettings(); syncProviderFields();` run here at init |
| 1323–1523 | `handleFile`, `processImage`, `downscaleImage`, `processVideo`, `sortFrames`, `seekTo`, `captureCanvas`, `extractFrames`, `fmtTime`, `renderFrames`, `updateSelCount` |
| 1524–1683 | metadata + EXIF GPS (`renderMeta`, `readExif`, `parseExifBuffer`, `parseTiff`, `readDMS`) |
| 1684–1831 | AI prompt + report rendering: `systemPrompt()`, `buildPromptText()`, `fallbackCopy`, `escapeHtml`, `renderReport(text)` |
| 1832–1991 | map engine: `TILES` (Esri World Imagery `sat`, Esri Topo, OSM), label overlay, `worldSize/lngToX/latToY/xToLng/yToLat`, `updateVerifyFrame`, `resetMapForFile`, `initMap`, `setMarker`, `positionMarker`, `renderMap` |
| 1992–2325 | overlay & measure: `applyOverlay`, `resetMeasure`, `addMeasurePointAt`, `haversineKm`, `bearingDeg`, `computeMeasure`, `updateMeasure`, `updateCenterReadout`, `setZoom`, `flyTo`, `parseCoordText`, `fitBounds`, `bindMapEvents`, `doSearch` (Nominatim), `scheduleElevation`, `fetchElevation` (Open-Meteo) |
| 2326–2403 | sun & shadow: `sunPosition(date, lat, lng)`, `compassDir`, `setSunDefaults`, `parseSunDate`, `computeSun` |
| 2404–2563 | candidates: `extractCandidates(text)` (parses `CANDIDATES_JSON: [...]`), `renderCandidates(list)` (chips), `renderPins`, `renderPinMarkers`, `hideMarkPop`, `showPlotFrame`, `showMarkPop` |
| 2564–2681 | map snapshot: `loadTile`, `drawSnapshotOverlays`, `snapshotMap(W,H,cb)` (canvas composed from tiles + pins + labels for reports) |
| 2682–2977 | reports: `checkedItems`, `buildReportHtml`, `buildReportText`, `printReport`, `copyReportText`, `downloadReportHtml` |
| 2978–3457 | per-frame & Q&A: `eachSystem`, `parseJsonLoose`, `sanitizeCandidates`, `analyzeOneFrame`, `clusterRadiusKm`, `recomputeConsensus`, `renderConsensus`, `frameOrdinal`, `plotPerFrameOnMap`, `renderFrameTable`, `updateSynthRow`, `updateQaVisibility`, `buildQaContext`, `qaSystem`, `stripCandidates`, `renderQaThread`, `sendQa`, `runPerFrame` |
| 3458–3626 | **AI transport**: `normBase`, `isAnthropicProvider`, `anthropicEndpoint`, `anthropicModel`, `anthropicBody`, `anthropicToOpenAi`, `apiAuthHeaders`, `proxyUsable`, `proxyFetch`, `aiPost`, `chatComplete` |
| 3627–3827 | history (`HIST_KEY`, `loadHistory`, `persistHistory`, `saveHistoryEntry`, `deleteHistory`, `restoreHistory`, `renderHistory`, `exportHistory`, `importHistoryText`) |
| 3828–4064 | multi-model compare (`parseCompareModels`, `compareSpreadText`, `compareClusters`, `renderCompareConsensus`, `useCompareConsensus`, `renderCompare`, `useCompareResult`, `runCompareModel`) |
| 4065–4384 | batch mode (`addBatchFiles`, `renderBatch`, `batchOpen`, `loadFileForBatch`, `batchProcessOne`, `runBatch`, `csvCell`, `makeThumb`, `batchDoneRows`, `buildBatchReportHtml`, `printBatchReport`) |
| 4385–4568 | crop tool (`cropSourceFrame`, `clampRect`, `drawCropPreview`, `drawCropBox`, `updateCropStage`, `cropToCanvas`) |
| 4569–4641 | export + init (listeners, `loadSettings()`, `applyLang()`, `initMap()`, SW registration) |

**State:** one module-level `state` object created in `handleFile()` — `{ file, kind, frames[], meta{}, analysis, duration, width, height, gps, exifDate, activeFrame, candidates[], pins[], perFrame[], consensus[], eachRunning, eachAbort, video, extracting, qa[], qaBusy, compare[], plotMarks[], plotSource }`. `map` object holds center/zoom/markers/tiles. `LANG` holds current language.

**Storage:** `localStorage["geoscope.ai.v1"]` = `{ base, model, key, compare, proxy }` (defaults: `https://api.openai.com/v1`, `gpt-4o`, `""`, `""`, `true`); `localStorage["arrpay2.history.v1"]` = array of history entries. Nothing is sent anywhere else; files never leave the browser.

---

## PART E — AI provider layer & the CORS proxy (the part that took the most debugging)

### Client (`aiPost` and friends)

- `isAnthropicProvider(base, key, model)` → true if base contains `anthropic.com`, **or** key starts `sk-ant-`, **or** base is empty/default OpenAI **and** model starts `claude`.
- `anthropicEndpoint(base)` → `…/v1/messages`; `anthropicModel(model)` → empty/`claude` becomes `claude-sonnet-4-6`.
- `anthropicBody(body, model, opts)` — top-level `system`, `image_url` data URLs → `{type:"image", source:{type:"base64", media_type, data}}`, merges consecutive same-role messages, `max_tokens = opts.maxTokens || 4096`.
- `aiPost(base, key, body, opts)` — used by everything (`chatComplete` wraps it):
  1. direct `fetch(url)` with `apiAuthHeaders` (`Authorization: Bearer` for OpenAI-compatible; `x-api-key` + `anthropic-version: 2023-06-01` + `anthropic-dangerous-direct-browser-access: true` for Anthropic);
  2. on a **network error** (browser CORS block appears as `TypeError: Failed to fetch`) and `proxyUsable()` → switch to `proxyFetch()`: `POST /api/proxy` with `x-upstream-url` and `x-upstream-headers` = base64(JSON of headers); sets `lastViaProxy = true` and **stays on the proxy** for retries (`viaProxyAttempt`);
  3. `handleRes()` parses JSON, maps errors to hints (`errNetFetch`, `errKeyHint`, `errAnthHint`, `errRelayHint`), retries 408/429/529/5xx up to 3 tries with backoff (`Retry-After` honoured, `opts.abort`, `opts.onRetry`), converts Anthropic responses via `anthropicToOpenAi`;
  4. `lastViaProxy` drives the "· routed via site proxy" suffix in `#apiTestOut`.
- `proxyUsable()` → `#aiProxy` checked and page protocol is http/https (`file://` never proxies).
- `fetchModels()` → GET `<base>/models` (Anthropic: strip `/messages` first) direct → proxy fallback; fills `#aiModelSel`, prefers current model → `claude-sonnet-4-6` → `claude-sonnet-4-5`.
- `syncProviderFields()` — `sk-ant-` key with default/empty base switches base to `https://api.anthropic.com/v1`; model filled with `claude-sonnet-4-6` where appropriate.
- **`healRelayBase(silent)` (round 20)** — if the key is non-empty and **not** `sk-ant-…`, yet requests would go to `api.anthropic.com` (e.g. base = `https://api.anthropic.com/v1`, or default OpenAI base + model `claude`), rewrite `#aiBase` to `RELAY_BASE` (`https://api.xpiki.com/v1`), fix model to `claude-sonnet-4-6` if needed, save, refresh hint, and (when not silent) print `↪ BASE URL was api.anthropic.com but this key isn't an Anthropic key — switched to the relay at https://api.xpiki.com/v1. Press Test connection.` in `#apiTestOut`. Called from `loadSettings()` (fixes saved broken state on page open), `testApiConnection()` and `fetchModels()` (silent). A real `sk-ant-` key is never touched.
- `updateProviderHint()` — `#apiProvHint` shows detected provider + final URL; when a non-`sk-ant-` key would hit `api.anthropic.com` adds `.warn` + `apiProvWarn` (tells the user to press "xpiki relay").
- Presets: `#btnPresetOai` (OpenAI base + gpt-4o), `#btnPresetAnth` (Anthropic base + claude-sonnet-4-6), `#btnPresetRelay` (xpiki relay base + claude-sonnet-4-6, hides model select, runs `testApiConnection()` immediately).

### Worker (`site/_worker.js`, Cloudflare Pages advanced mode)

- `/api/proxy`: OPTIONS → 204; GET/POST only (else 405). **Origin check** against `ALLOWED_ORIGINS` = `https://www.moehtetthar.cv`, `https://moehtetthar.cv`, `https://arrpay2ai.pages.dev` + suffix `.arrpay2ai.pages.dev`; if no `Origin` header, falls back to `Referer`. Upstream URL must be `https:` and hostname in `ALLOWED_HOSTS` (api.xpiki.com, api.aiplus.cyou, api.openai.com, api.anthropic.com, api.deepseek.com, openrouter.ai, api.groq.com, api.mistral.ai, api.together.xyz, api.fireworks.ai, api.x.ai, api.perplexity.ai, api.moonshot.ai/.cn, api.siliconflow.cn, api.cerebras.ai, generativelanguage.googleapis.com, aihubmix.com, api.302.ai, api.302ai.cn, api.laozhang.ai, api.gpt.ge, api.oaipro.com, api.chatanywhere.tech/.com.cn, api.xyhelper.com, api.xty.app) or suffix `.xpiki.com`, `.aiplus.cyou`, `.arrpay2ai.pages.dev`. Decodes `x-upstream-headers` (base64 JSON), strips host/cookie/origin/referer/content-length, forwards body, `redirect: "follow"`, **150 s AbortController → 504** JSON, returns upstream status/body with `Content-Type` + `Cache-Control: no-store`. Errors: JSON `{error:{message,type:"proxy_error"}}` with 400/403/405/502/504.
- Everything else → `env.ASSETS.fetch(request)`.
- To allow another provider: add host/suffix to the allowlist and redeploy.

### Why the proxy exists (verified facts)

- `https://api.xpiki.com/v1/models`, `/v1/chat/completions` (text + vision data-URL images) and `/v1/messages` (Anthropic format) all work from curl with the user's key (HTTP 200, OpenAI-format responses for `/chat/completions`).
- The relay's **OPTIONS/POST responses contain NO `Access-Control-Allow-Origin` header** (preflight is 204 with allow-headers/methods, but no ACAO) → browsers block direct calls with `Failed to fetch`. That was the original "မရပါဘူး".
- `api.anthropic.com` from this sandbox returns 403 "Request not allowed" even with no key (egress/geo block) — not key-specific.
- The relay key `sk-qZOa…` is NOT an Anthropic key; pointing it at `api.anthropic.com` returns 401 `invalid x-api-key`.

### Prompt contract

`systemPrompt()` ends with: output exactly one line `CANDIDATES_JSON: [{"lat":…,"lon":…,"label":"…","confidence":"low|medium|high"}]` — `[]` if coordinates aren't justified. `extractCandidates` / `parseJsonLoose` parse it; `stripCandidates` hides it. If the model returns `CANDIDATES_JSON: []` the UI says "No coordinates were returned, so search the map manually." — expected behaviour, not a bug (happened with the user's monitor-recording video: the model answered `[]` with a long honest analysis).

---

## PART F — i18n rules

- `DICT.en` and `DICT.my` — **342 keys each**, must stay in parity (same keys, same `{placeholders}`).
- UI text via `data-i18n`, `data-i18n-ph`, `data-tip` attributes or `t("key", {a:…})`. `applyLang()` rewrites the DOM and calls `updateProviderHint()` at the end.
- `LANG` always starts `"en"`. Toggle: `.lang-switch button[data-lang="my"|"en"]`.
- **Never declare a local variable named `t`** — it shadows `t()`. (Round 17 bug: `var t = times[idx]` in `extractFrames` and `var t = dur * …` in the `btnMoreFrames` handler silently broke frame extraction — only 1 frame came out.)

---

## PART G — This conversation, round by round

**Origin (before round 10):** user asked (Burmese, with 3 reference images) for a site where you upload a video/photo and it verifies and reveals the location. Built `geoscope.html` as a single-file app; later asked for a design refresh (lavender/periwinkle/peach glassmorphism, "not obviously AI-made"), renamed to **Arrpay2 Ai**, English-default UI + EN/မြန်မာ toggle, click-only "i" tooltips, logo instead of the black globe, deployed to Cloudflare Pages (`arrpay2ai`) and connected custom domain **www.moehtetthar.cv**. Then OG/meta/404/AI-analysis polish, analysis history + multi-model compare + crop tools, PWA + consensus + coordinate parser, batch mode + CSV + per-frame map plotting + combined batch report + coloured chips/markers + marker popup (rounds 10–16).

**Round 17/18 — "သုံးမရသေးဘူးနော် … ဒါက claude api key … Air-Force-One-fdown.net.mp4 … လုပ်ကြည့်ပါအုံး"** (screenshot: BASE URL `https://api.openai.com/v1`, MODEL `claude`, "Failed to fetch", only frame 1 extracted).
- Found and fixed the `t` shadowing bug in `extractFrames` / `btnMoreFrames` (only 1 frame was extracted).
- Added native Anthropic Messages API adapter (`isAnthropicProvider`, `anthropicEndpoint`, `anthropicBody`, `anthropicToOpenAi`), provider detection + presets (OpenAI / Claude), Test connection button, provider hint, clearer error hints (`errNetFetch`, `errKeyHint`, `errAnthHint`, `errRelayHint`), default model `claude-sonnet-4-6`.
- Discovered the user's key is not an `sk-ant-` key and `api.anthropic.com` rejects it → told user it's a relay key and asked for the relay's BASE URL. Deployed `36d7141b`.

**Round 19 — "ဒီကနေဝယ်ထားတာ"** (screenshot of seller page: BASE URL `https://api.xpiki.com`, "Claude专属稳定链路", backup `https://api.aiplus.cyou/claude-gw`).
- Verified the relay works via curl (models list, text chat, vision with a real frame extracted from the user's video → "A hand holds a monitor displaying an aerial view of a rural landscape with a dirt road."). Backup link returned 404 on OPTIONS — not verified.
- Found the missing CORS header → built `site/_worker.js` `/api/proxy` and the client fallback (`proxyFetch`, `proxyUsable`, `apiAuthHeaders`, `lastViaProxy`, `viaProxyAttempt`), added **Fetch models** (`#btnFetchModels`, `#aiModelSel`), `#aiProxy` checkbox persisted in settings, new i18n keys (`apiFetchModels`, `apiFetchingModels`, `apiModelsOk`, `apiPickModel`, `apiNoModels`, `apiProxy`, `apiProxyOn`), default model `claude-sonnet-4-6`, updated footer/tips.
- Added the `apiProvWarn` warning for relay keys aimed at `api.anthropic.com` and a 150 s Worker upstream timeout (504 so the client retries).
- Tests: mocked-fetch harness (fallback, fetch models, proxy off, 502 retry, Anthropic-style via relay proxy, full analyze via proxy, persistence, Burmese, warning) + Worker tests via `wrangler pages dev` + live CDP E2E on www.moehtetthar.cv with the user's real video: 12 models fetched via proxy, Test "Connected · claude-sonnet-4-6 · routed via site proxy — OK", 12 frames, analysis returned a long honest report ending `CANDIDATES_JSON: []` (monitor recording → no coordinates justified), 0 JS errors. Deployed `5b7b785b` → `67a0b678` → `2587124d`; live proxy chat 8/8 × 200.

**Round 20 (same day) — GitHub publish + backup** ("github မှာ ဖိုင်တစ်ခုဆောက်ပြီး သိမ်းထားပေးပါ … backup ဖိုင်ကောသိမ်းထားပေးနော်").
- Created public repo **moehtetthar9900/arrpay2ai** (`index.html`, `site/`, `backup/arrpay2ai-2026-12-19.html`, `README.md`, `HANDOFF.md`) and private repo **moehtetthar9900/arrpay2ai-backup** (`snapshot/` html + site dir + zip, restore README). Local backups in workspace `backup/`. Scanned for secrets — none in the repos.

**Round 21 — 2026-12-22 — "မရပါဘူး"** (screenshot: BASE URL `https://api.anthropic.com/v1`, MODEL `claude-sonnet-4-6`, key masked, "✗ invalid x-api-key", warning line visible, bottom "Failed: invalid x-api-key — Direct Anthropic keys start with sk-ant-…").
- Diagnosis: the relay key was still valid (curl 200 on models + chat), the site was up; the user's saved settings still had BASE URL `api.anthropic.com`, so requests went to Anthropic directly and got 401. The warning text was shown but the user didn't change the field.
- Fix: added **`healRelayBase()`** (auto-switch to `https://api.xpiki.com/v1` when a non-`sk-ant-` key would be sent to `api.anthropic.com`; runs on load, Test connection and Fetch models), added **`#btnPresetRelay` "xpiki relay"** button (fills base + model and runs Test connection automatically), updated `apiProvWarn` wording, new i18n keys `apiPresetRelay`, `apiRelayHealed` (342 keys each), hint now refreshes after healing.
- Tests: harness `/tmp/mk_r20_test.py` seeded the exact broken saved state → on load base became `https://api.xpiki.com/v1`, note shown, Test → `✓ Connected · claude-sonnet-4-6 · routed via site proxy — OK`; Anthropic preset + relay key → warn → Test auto-heals; xpiki preset with no key → "Enter an API key", with key → Connected; real `sk-ant-` key + Anthropic base NOT healed (still 401 with hint); Burmese OK; 0 JS errors. Live CDP check on www.moehtetthar.cv with the seeded broken state: healed on load and Test → Connected in 3.7 s via proxy.
- Deployed **754f29ef** (2026-12-22), live `index.html` 299,819 bytes, byte-identical to local. This document + updated HANDOFF/README/backups pushed to both repos.

---

## PART H — How to edit, test, deploy

### Edit loop
1. Edit `geoscope.html` in the workspace (or `index.html` in the repo). Keep it a single file; no build step.
2. Syntax check: extract the largest `<script>` block to `/tmp/main.js` and `node --check /tmp/main.js`.
3. i18n check: extract the `en` / `my` blocks inside `var DICT = { … \n  };`, compare key sets and `{placeholder}` sets, ensure new keys are used via `t("key")` / `data-i18n` / `data-i18n-ph` / `data-tip`.
4. Run the harness tests (pattern below) — at minimum the round-19/20 proxy + heal tests and a regression of analyze flow.
5. Copy: `cp geoscope.html site/index.html`.
6. Deploy (see below), then verify live (`curl` the page, `cmp` with local, grep for new markers, test `/api/proxy` with `Origin: https://www.moehtetthar.cv`).

### Deploy
```bash
CI=true CLOUDFLARE_API_TOKEN=<token> CLOUDFLARE_ACCOUNT_ID=<account-id> \
  npx --yes wrangler@latest pages deploy "/Users/software/WorkBuddy AI/spaces/2026_12_17_17-08-07/site" \
  --project-name=arrpay2ai --branch=main --commit-dirty=true --commit-message="<summary>"
```
Use the Cloudflare API token and account id the user provides (ask them — they are **not** stored in this repo; the token shared in chat on 2026-12-19 should be rotated, see Part K). Never put the token in the repo — GitHub push protection blocks commits containing it.

### Test harness pattern (headless Chrome, mocked fetch)
1. Python script reads `geoscope.html`, optionally injects a `<script>` in `<head>` to pre-seed `localStorage`, injects a `<script>` harness before `</body>` that: records `#jserr` for `error`/`unhandledrejection`; replaces `window.fetch` with a mock (simulate CORS failure for `api.xpiki.com` → `Promise.reject(new TypeError('Failed to fetch'))`, serve `/api/proxy` by decoding `x-upstream-headers` base64, return JSON); drives the real UI (`setVal`, `.click()`), waits with `MutationObserver`+timeout, writes results to `<div id="TAG">`.
2. Serve over http (not file://) so `proxyUsable()` is true: `python3 -m http.server 8899 --bind 127.0.0.1 --directory /tmp` with `run_in_background=true`.
3. Run: `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --disable-gpu --no-sandbox --user-data-dir=/tmp/chrome_test --virtual-time-budget=60000 --dump-dom "http://127.0.0.1:8899/test.html" > dom.html` then regex `<div id="TAG">…</div>`.
4. Real video / live-site tests: Node 22 CDP script (built-in `WebSocket`, Chrome `--remote-debugging-port=9336`, `Runtime.evaluate` with `awaitPromise:true`, `DOM.setFileInputFiles` to upload a local file, `Page.captureScreenshot` with `clip`). `--virtual-time-budget` cannot complete video seeking.
5. Worker tests: `npx wrangler@latest pages dev "<...>/site" --port 8788 --ip 127.0.0.1` in background; curl `/api/proxy` with `Origin: https://www.moehtetthar.cv` (models GET, chat POST, vision POST, bad origin 403, bad host 403, http upstream 400, PUT 405).

> `/tmp` is wiped between sessions — harness scripts from earlier rounds are gone; recreate from the pattern above (they are short). Keep new test scripts inside the repo if they need to survive.

---

## PART I — Gotchas & lessons

- Declare `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER`, `RELAY_BASE` near the top (before the settings block runs) — `var` hoisting once left them `undefined` and crashed init.
- Never name a variable `t` (see Part F).
- `site/_worker.js` puts Pages in advanced mode; `env.ASSETS.fetch` serves static files. Without it `/api/proxy` 404s and relay providers fail again.
- The service worker only intercepts GET → `POST /api/proxy` unaffected; bump `CACHE` in `sw.js` if shell assets change.
- Harnesses mocking `URL.createObjectURL` must only intercept json/csv/html blobs; `window.open` stub must return `{document:{open,write,close}}`.
- Background processes in Bash tool calls must use `run_in_background=true` (a `(cmd &)` subshell dies with the call).
- Sandbox curl to Cloudflare edge occasionally returns `status=000` with connect time 0 — retry before blaming the site. The relay itself is ~2–3 s per small chat call, sometimes much slower (35 s observed once).
- Model output `CANDIDATES_JSON: []` is valid — don't treat "no coordinates" as a failure.
- The relay has no CORS headers; never call it directly from a browser and expect it to work.
- `api.aiplus.cyou/claude-gw` backup path is unknown (404) — don't hardcode it as working.
- Keep `index.html`, `site/index.html`, and `backup/arrpay2ai-YYYY-MM-DD.html` in sync (sha256 `c1838751…` was the 2026-12-19 snapshot; the 2026-12-22 snapshot is the current one — recompute after edits).

---

## PART J — Backlog / ideas for the next session

- Retry inside `fetchModels()` on transient network errors (aiPost retries already; fetchModels doesn't).
- Streaming responses (SSE) for long analyses — Worker already streams `resp.body`.
- Let the user manage the proxy host allowlist at runtime (KV/config) instead of editing `_worker.js`.
- Optional Thai / Chinese UI dictionaries (DICT structure is ready).
- "No coordinates" UX: when the model returns `[]`, offer a one-click "ask again with more frames / per-frame" suggestion.
- Replace Esri tiles if licensing requires it.
- Add the harness test scripts into the repo (`tests/`) so they survive `/tmp` cleanup.

---

## PART K — Security & housekeeping

- **Secrets that were shared in chat and should be rotated:** the Cloudflare API token (`cfut_…`) and the relay API key (`sk-qZOa…`). They are NOT stored in any repo or in the site code — only in the user's browser `localStorage` and in this chat history.
- The proxy Worker only accepts requests whose `Origin`/`Referer` is this site, only forwards to https upstreams on its allowlist, forwards the key only to that upstream for that request, logs/stores nothing. The key still passes through Cloudflare's Worker in memory during the request — the UI checkbox label says so.
- After any change: update local backups (`backup/arrpay2ai-YYYY-MM-DD.html` + zip of `site/`), push the public repo (`index.html`, `site/`, `backup/`, docs) and the private backup repo (`snapshot/`), and keep `HANDOFF.md` / `PROJECT_CONTEXT.md` line numbers and round log current.
