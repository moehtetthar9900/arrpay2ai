# PROJECT_CONTEXT — Arrpay2 Ai: full project + conversation context

> Written **2026-12-22** for whoever picks this project up next (human or AI). Read this first, then `HANDOFF.md` for the code map.
> Snapshot: `index.html` = **514,399 bytes / 7,604 lines** (round 28), Cloudflare Pages deployment **599e9b1c**, live at https://www.moehtetthar.cv.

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

Everything runs in the browser; the only external traffic is map tiles (Esri / OSM / Esri Wayback), Nominatim search, Wikipedia/Overpass via `/api/geo`, Open-Meteo elevation, and the AI endpoint the user configures (through the site's own Worker proxy when the provider blocks browser CORS). Audio transcription (R28) also goes to the configured endpoint's `/audio/transcriptions` (Whisper-compatible) — the audio never leaves the browser except for that upload.

### Live / repos

| Item | Value |
|---|---|
| Live site | https://www.moehtetthar.cv (also `arrpay2ai.pages.dev`) |
| Cloudflare Pages project | `arrpay2ai`, branch `main`, advanced mode because of `site/_worker.js` |
| Public repo | https://github.com/moehtetthar9900/arrpay2ai — `index.html`, `site/`, `backup/`, `README.md`, `HANDOFF.md`, `PROJECT_CONTEXT.md` |
| Private backup repo | https://github.com/moehtetthar9900/arrpay2ai-backup — `snapshot/` (html + site dir + zip) + restore notes |
| Local workspace | `/Users/software/WorkBuddy AI/spaces/2026_12_17_17-08-07/` — `geoscope.html` (working source), `site/` (deploy dir), `backup/` (dated html + zip) |
| Latest deployment | `599e9b1c` (2026-12-22, round 28), live `index.html` = 514,399 bytes, sha256 `45d7be37…`, byte-identical to local |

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
- `#aiStatus`, `#aiOut` (rendered markdown-ish report; `.on` when visible, `.streaming` while tokens are arriving — adds a blinking caret), `#nextSteps` (shown when an analysis or synthesis returns `CANDIDATES_JSON: []`: `#btnNsRetry` ask again, `#btnNsEach` frame-by-frame, `#btnNsMore` add more frames & re-analyze — hidden for images), `#candRow` (candidate chips `.chip.c0…c5`, click to fly to candidate)
- **R25 Field check** `#fieldWrap` (`#btnFieldCheck`, `#btnFieldClear`, `#fieldStatus`, `#fieldOut`): per-candidate verdict cards `.fc-card` (`.fc-verdict.yes|no|uncertain`, `.fc-fact` place/wiki/POI/satellite facts, `.fc-ev` ✓ evidence / `.fc-ev.bad` ✕ mismatches, `.fc-apply` refined spot button, `.fc-fly` zoom button). State `state.fieldChecks[]` (`{lat,lon,label,consistent,matchScore,evidence[],mismatches[],refined,place,geo,wiki[],poi[],sat{context,detail},verdictConfidence,summary,text}`).
- **R25 Detail reading** `#detailWrap` (`#btnDetailPass`, `#btnDetailClear`, `#detailStatus`, `#detailOut`): card with `.dt-quote` (sign/plate text), `.dt-tag` (script/confidence), `.dt-list`. State `state.detailPass` (`{time,readable,signs[],plates[],landmarks[],clothing[],otherClues[],note,text,crops}`).
- **R26 map engine**: `#mapWorld` now holds two layers — `#mapPrev` (ghost of the previous zoom, scaled `2^(z−lastZoom)`) and `#mapCur` (current base + label tiles); `#mapLoad` chip shows loading / slow / fail; wheel events are accumulated (350 ms window, 90 px notch, 20 px Ctrl) so trackpads zoom one step per notch; provider zoom caps mean z20/z21 are never requested (at Mandalay the map caps at `Zoom 20 · ×4`); old tiles stay visible as a ghost until the new zoom has ≥60 % loaded; label tiles load 180 ms after base tiles. State additions on `map`: `jobs`, `queue`, `active`, `failedTiles`, `failNoticeUntil`, `prevTimer`, `lastZoom`, `lastLat`, `lastLng`, `lastTz`, `lastLayer`, `tileZoom`, `overzoom`, `probeCache`, `probing`, `retries`.
- **R27 clues / imagery over time / terrain horizon / verdict**:
  - `#clueBox` (`#clues`, `#cluesHint`) — caption, speech/background, on-screen text; read via `getClues()`, stored in `state.clues`, included as `userClues` in the analysis prompt, as `USER-PROVIDED CLUES` in Field check and in the Verdict prompt.
  - `#btnImageryTime` + `#timeWrap` (`#timeStatus`, `#timeOut`, `#btnTimeClear`) — `imageryTimeAt(lat, lon, cb)` → `{lat, lon, at, url, shots:[{rel, relDate, date, resM, z, mpp, fromMeta}]}`: Esri Wayback config → ~12 release probes → Esri acquisition metadata (`SRC_DATE`, `SRC_RES`) → ≤4 distinct dates → same-extent strip (z18, z17 fallback). Cached in `IT_CACHE` (per run) and `localStorage["geoscope.wb.v1"]` (config, 7 days).
  - `#btnTerrain` + `#terrainWrap` (`#tnBearing`, `#tnDist`, `#tnEye`, `#btnTerrainRun`, `#btnTerrainClear`, `#terrainStatus`, `#terrainOut`) — `terrainProfile(lat, lon, bearing, distKm, eyeM, cb)` → `{lat, lon, bearing, distKm, eyeM, elev0, minElev, maxElev, maxAngle, maxAtKm, ds[], sky[], url}` (100 Copernicus DEM samples via Open-Meteo, skyline chart canvas). `TR_CACHE` per run; `terrainOpts()` reads the inputs.
  - `#btnVerdict` + `#verdictWrap` (`#verdictStatus`, `#verdictOut`, `#btnVerdictClear`) — `runVerdict()` → `state.verdict` `{lat, lon, label, precisionM, confidence, whyBest[], checks[{name,status,note}], limits[], nextSteps[], summary, text, at, snap, evidence}`; card `.vd-head`, `.vd-coord`, `.vd-chip.prec|high|medium|low`, `.vd-snap` (satellite snapshot + dashed `±N m` circle), `.vd-list`, `.vd-checks` (`.vd-st.pass|partial|fail`), buttons `.vd-show` / `.vd-add`. `verdictTextLines(L)` feeds reports.
  - Field check cards now carry `Over time` / `Horizon` facts and `.fc-evi` (timeline + horizon thumbnails); JSON export adds `clues`, `imageryTime`, `terrain`, `verdict`, and per-field-check `imagery` / `terrain`.
- **R28 transcription / date picker / swipe / panorama / accuracy circle / history**:
  - **Audio transcription**: settings `#aiTransModel` (persisted as `trans`, default `whisper-1`); `#btnTranscribe` (transcribes the loaded video) and `#btnAudioFile` → hidden `#audioInput` (`accept="audio/*,video/*"`), status `#transStatus.clue-st`. Decodes in-browser to 16 kHz mono WAV (`encodeWav16`, `decodeTo16k`, cap 600 s), POSTs multipart to `<base>/audio/transcriptions` (`verbose_json` → `json` fallback, direct → `/api/proxy` multipart via `proxyRawPost`); transcript is appended to `#clues`, stored as `state.transcript = {text, language, duration, usedSec, truncated, model, at}` and saved in history. Rejected for Anthropic providers (`trProvider`).
  - **Imagery over time**: `#timeWrap` now has `.tn-row.it-pick` with `<select id="itFrom">`, `<select id="itTo">` (first option `itAuto` = automatic spread) and `#btnTimeRun`; `populateItDates()` fills both from `wbConfig`; `imageryTimeAt(lat, lon, cb, opts)` accepts `opts.rels` (custom release list) and each shot now carries `img` (512 px data URL). `renderImageryTime()` adds a before/after **swipe widget** `.it-swipe` → `#itSw` (`--split:50%`, bottom full `#itSwB`, top clipped `#itSwA` via `clip-path: inset(0 calc(100% - var(--split)) 0 0)`, bar + knob, date labels), `#itSwRange`, selects `#itSwA`/`#itSwB` to pick the two dates, `itDedupe` note when two releases share an acquisition date.
  - **360° horizon panorama**: `#btnPano` in `#terrainWrap`, `#panoStatus`, `#panoOut`. `panoramaAt(lat, lon, distKm, eyeM, cb)` → 12 bearings × 50 samples (600 Copernicus DEM points in 6 × 100-point Open-Meteo calls), returns `{points:[{bearing, elev0, maxAngle, maxAtKm, sky}], maxBearing, maxAngle, maxAtKm, minBearing, minAngle, meanAngle, url, …}`; `drawPanorama()` 720×300 chart with bearing ticks, max marker; `renderPanorama()` shows the image + 4 `.tn-stat` chips. Also computed for the verdict's best candidate (`rec.pano`) and sent to the model as a line + image; `.vd-pano` + `.vd-pano-line` in the verdict card.
  - **Live-map accuracy circle**: `.vd-circle` button in the verdict card toggles `state.showCircle`; `renderPinMarkers()` appends `div#accCircle.acc-wrap` (`.acc-lbl` `±N m`) at the verdict point with diameter `precisionM / metersPerPixel` px; `zoomForRadius(lat, rM)` flies to a zoom where the radius is ≈60 px.
  - **History**: entries store `clues, verdict, imageryDates, terrain, panorama, transcript`; top entry updates in place within 30 min; `restoreHistory` restores clues + verdict + transcript; `importHistoryText` sanitises the new fields; history meta shows `±N m lat, lon` when a verdict exists. HTML report adds verdict panorama + `secPano`; text report adds `txtPano`; JSON export adds `transcript`, `panorama`, `imageryTime.custom`/`rels`, `verdict.pano`.
- **R24 map extras**: `#mapCross` centre crosshair, `#mapZoomLvl` badge (`Zoom 19 · ×2`), `#centerDms` DMS readout, `#mapView` focusable (arrow keys pan, `+`/`-` zoom), wheel/double-click anchored zoom; `state` has `tileZoom`, `overzoom`, `probeCache`, `probing`, `retries`; `map` object also carries `gpsSrc` on `state`.
- `#btnSynthRow`: `#btnSynth` (synthesize final report from per-frame results), `#btnRetryFailed` (retry failed frames)
- `#frameTable` (per-frame results: `.ft-dot.cN`, `.ft-cand`, row per frame, click to show frame), `#consensusBox` (clustered consensus with radius `#clusterKm` default 25 km), `#qaBox` (follow-up Q&A thread `#qaThread`, input `#qaInput`, `#btnQaSend`)
- **Verify panel** `#verifyPanel`: frame preview (`#verifyImg`, `#verifyFrame`, opacity slider `#ovOpacity`), map (`#map`, `#pinLayer` with `.pin-wrap` markers, `.pin-wrap.plot` per-frame plot markers, tile layers `#tiles` + `#tileLabels`, `#centerCoord`, `#zoomBtns`), place search `#mapSearch` + `#btnSearch`, elevation readout, measure tools (`#btnMeasure`, `#measureInfo`), coordinate jump `#coordInput` + `#btnCoordGo`, sun/shadow (`#sunDate`, `#btnSun`, `#sunElev`, `#sunAz`, `#sunShadow`, `#sunRatio`), Google Maps / OSM open buttons, `#markerPop` popup (`#mpZoom`, `#mpFrame`, `#mpClose`, `.mp-title`, `.mp-sum`, `.mp-img`) with `showMarkPop(mi)` / `showPlotFrame(fi)`.
- **Compare panel** (multi-model results, consensus across models, "use this result").
- **History panel** (`HIST_KEY = "arrpay2.history.v1"`, max 20 entries, restore/delete/export/import).
- **Batch panel**: `#batchInput`, `#batchList` rows, `#btnBatchRun`, `#btnBatchReport`, `#batchBar`, CSV export via `#btnExport` when batch active.
- **Crop tool**: crop box on the active frame → new frame (`cropToCanvas`).

**Reports:** `buildReportHtml(mapSnap, autoPrint)` (printable, embeds a canvas map snapshot via `snapshotMap`), `buildReportText()`, `printReport()`, `copyReportText()`, `downloadReportHtml()`; batch: `buildBatchReportHtml(autoPrint)` + `printBatchReport()`. Export: JSON (`#btnExport`) and CSV (`csvCell`, batch rows).

**PWA:** `site/site.webmanifest`, `site/sw.js` (cache `arrpay2-shell-v2`, **GET only**, **skips `/api/*`**, navigation network-first, static cache-first), icons `favicon.svg`, `favicon-32.png`, `apple-touch-icon.png`, `icon-512.png`, `og-image.png`; `404.html`; `_headers` (nosniff, referrer policy, SAMEORIGIN, permissions-policy; cache rules for png/svg/sw.js/js).

---

## PART D — Code architecture (`index.html`)

Single `<script>` IIFE, `"use strict"`. Section index (line numbers for the 2026-12-22 snapshot; search for the `/* ---------- … ---------- */` banner if lines shift):

| Lines | Section / key functions |
|---|---|
| 1001–1503 | globals: `MAX_AI=12`, `MAX_FRAMES=48`, `DEFAULT_BASE`, `ANTHROPIC_BASE`, `ANTHROPIC_VER`, `RELAY_BASE="https://api.xpiki.com/v1"`, `state` (R28: `clues`, `imageryTime`, `terrain`, `verdict`, `verdictBusy`, `panorama`, `panoramaBusy`, `showCircle`, `transcript`, `transBusy`), `var DICT = { en:{…}, my:{…} }` (**508 keys each**) |
| 1504–1547 | i18n: `LANG`, `framesLabel`, `t(key, vars)`, `applyLang()` (R28: also re-renders panorama), `setLang()` — `LANG` always boots as `"en"` |
| 1548–1603 | dropzone, checklist, lang switch, click-only tooltips |
| 1604–1785 | settings: `LS_KEY="geoscope.ai.v1"`, `loadSettings`, `healRelayBase`, `saveSettings` (R28: `trans`), `syncProviderFields`, `updateProviderHint`, `testApiConnection`, `fetchModels` (retries 408/429/5xx + network, 3 tries), presets/listeners |
| 1786–1850 | `handleFile` (R28: resets panorama/transcript state + wraps, clears `#clues`) |
| 1851–2020 | `processImage`, `downscaleImage`, `processVideo` (R25: calls `readVideoMeta`), `sortFrames`, `seekTo`, `captureCanvas`, `extractFrames`, `addMoreFrames` |
| 2021–2060 | `fmtTime`, `renderFrames`, `updateSelCount` |
| 2061–2306 | metadata + parsers: `renderMeta` (R25: GPS source EXIF/XMP/video, no-GPS hint), `readExif` (EXIF + XMP merge), `parseExifBuffer`, `parseTiff` (R25: DateTimeOriginal/DateTime), `parseXmpDms`, `parseXmpGps`, `readVideoMeta` (ISO-6709 `©xyz`/`com.apple.quicktime.location.ISO6709` + creationdate), `readDMS` |
| 2307–2524 | AI analysis: `PROMPT_RULES` (R27: field check includes imagery over time + terrain horizon + verdict; clues are leads not facts), `systemPrompt()`, `buildPromptText()` (R27: `userClues`), `fallbackCopy`, `btnAnalyze` handler (streaming paint), next-step actions (`hideNextSteps`, `showNextSteps`, `selectSpread`, `#btnNs*`), `escapeHtml`, `renderReport()` |
| 2525–2705 | **verify frame + map state**: `var map` (incl. `tileZoom`/`overzoom`/`probeCache`/`probing`/`retries`/`jobs`/`queue`/`failedTiles`/`failNoticeUntil`), `MIN_ZOOM=3`/`MAX_ZOOM=21`/`MAX_OVERZOOM=2`, `MAX_TILE_ZOOM`/`ASSUMED_TILE_ZOOM`/`TILE_MAX_ACTIVE`/`TILE_MAX_RETRY` (R26), `TILE_LAYERS`, `labelTileUrl`, `worldSize/lngToX/latToY/xToLng/yToLat`, `viewOffsetX`, `clampZoom`, `centerTileKey`, **R24** `fmtCoord` (6 dp), `fmtDms`, `fmtDmsPair`, `nativeTileZoom` (R26 provider caps + optimistic z18 until probed), `resolveZoom`, `updateZoomBadge`, `notifyMapMsg`, `checkNativeZoom` (R26: 7 s probe, steps back on blank, re-renders on real z19) |
| 2706–3066 | **R26 tile engine**: `ensureMapLayers` (`#mapPrev` ghost / `#mapCur`), `tilePump` (≤8 concurrent, centre-first queue), `tileFinished` (retries with backoff `min(6000, 600·2^n)` ≤5, `failedTiles`), `cancelTileJob`, `updateMapLoading` (`#mapLoad` chip: loading / slow / fail), `dropPrev`/`maybeDropPrev` (drop ghost when settled or ≥60 % loaded), `promoteCurToPrev` (scaled ghost of previous zoom, `k=2^(z−lastZoom)`), `scheduleLabels` (180 ms debounce) → `renderLabels`, `resetMapForFile` |
| 3067–3476 | `initMap` (2953), `setMarker`, `positionMarker`, `renderMap` (2990, R26: `tz=nativeTileZoom(z)`, `sc=2^(z−tz)`, centre-first base tiles into `#mapCur`, cancel unneeded, labels debounced, world transform `translate(w/2,h/2)`, credit `· upscaled ×N`, `checkNativeZoom()`) + overlay & measure: `applyOverlay`, `resetMeasure`, `addMeasurePointAt`, `haversineKm`, `bearingDeg`, `computeMeasure` (R24: 3-dp km / 0.1 m, bearing 0.1°), `updateMeasure`, `updateCenterReadout` (R24: 6 dp + `#centerDms`), `setZoom(z, anchorX, anchorY)` (R24: anchor-preserving), `flyTo`, `parseCoordText`, `fitBounds`, `bindMapEvents` (R24: wheel/dblclick anchored zoom, keyboard pan/±; R26: wheel-delta accumulation — 350 ms window, 90 px notch / 20 px Ctrl, so trackpad swipes no longer race to z21), `doSearch` (R25: `/api/geo?type=search` first, Nominatim fallback), `scheduleElevation`, `fetchElevation` |
| 3477–3554 | sun & shadow (`sunPosition`, `compassDir`, `setSunDefaults`, `parseSunDate`, `computeSun` — R24: 0.1° output) |
| 3555–3676 | candidates + pins: `extractCandidates`, `renderCandidates` (6 dp chips), `renderPins` (6 dp), `renderPinMarkers` (R28: `#accCircle.acc-wrap` + `.acc-lbl` when `state.showCircle`), `hideMarkPop`, `showPlotFrame`, `showMarkPop` |
| 3677–3730 | plot marker popup helpers |
| 3731–3848 | map snapshot to canvas (`loadTile`, `drawSnapshotOverlays`, `snapshotMap(W,H,cb)`) |
| 3849–4190 | reports: `checkedItems`, `buildReportHtml` (R28: verdict panorama image + `secPano`), `buildReportText` (R28: `txtPano`), `printReport`, `copyReportText`, `downloadReportHtml` |
| 4191–4612 | per-frame analysis, consensus, Q&A (`eachSystem`, `parseJsonLoose`, `sanitizeCandidates`, `analyzeOneFrame`, `recomputeConsensus`, `renderConsensus`, `renderFrameTable`, `updateSynthRow`, `updateQaVisibility`, `buildQaContext`, `qaSystem`, `stripCandidates`, `renderQaThread`, `sendQa`, `btnSynth`, `btnRetryFailed`) |
| 4613–5669 | **R27/R28 clues + transcription + imagery over time + terrain + panorama + verdict**: `getClues`; **R28** `transcribeOpts`, `encodeWav16`, `readFileArrayBuffer`, `decodeTo16k`, `multipartBody`, `proxyRawPost`, `transcribeWav`, `fmtSecs`, `setTransStatus`, `runTranscribe`; Wayback — `wbConfig` (R28: `wbPending`), `wbCompose` (R28: shot `img`), `imageryTimeAt(lat,lon,cb,opts)` (R28: `opts.rels`, `shots[].img`), `populateItDates`, `runImageryTime` (R28: `#itFrom`/`#itTo`), `renderImageryTime` (R28: swipe `#itSw`, `#itSwA`/`#itSwB`, `#itSwRange`); terrain — `destPoint`, `drawHorizon`, `terrainProfile`, `terrainOpts`, `runTerrain`/`renderTerrain`; **R28** `drawPanorama`, `panoramaAt` (12 × 50 = 600 pts in 6 × 100 chunks, `PN_CACHE`), `renderPanorama`, `runPanorama`; verdict — `verdictSystem`, `runVerdict` (R28: `panoramaAt` for best candidate → prompt line + image + `rec.pano`), `renderVerdict` (R28: `.vd-pano`, `.vd-circle`, `.vd-pano-line`), `verdictTextLines` (R28: panorama line) |
| 5670–6015 | **R25 field check**: `geoQuery`, `geoReverse`, `geoWiki`, `geoPoi`, `geoPlaceText`, `metersPerPixel` + **R28** `zoomForRadius`, `snapshotAround(lat,lon,z,W,H,labels,cb,circleM)` (R27: optional dashed accuracy circle + `±N m` label), `extractJsonAfter`, `stripFieldJson`, `fieldSystem` (R27: imagery over time + terrain horizon + clues), `renderFieldChecks`, `runFieldCheck` (R27: also calls `imageryTimeAt` + `terrainProfile`; R28: saves history at chain end) |
| 6016–6255 | **R25 detail reading**: `unsharpCanvas`, `makeDetailCrops` (4 overlapping quadrants, 2× + sharpen), `detailSystem`, `renderDetailPass`, `runDetailPass` (+ `#btnDetailPass`/`#btnDetailClear`) |
| 6256–6530 | `runPerFrame`, `btnAnalyzeEach` stop/start handler; **AI transport**: `normBase`, `isAnthropicProvider`, `anthropicEndpoint`, `anthropicModel`, `anthropicBody` (sets `stream:true` when asked), `anthropicToOpenAi`, `apiAuthHeaders`, `proxyUsable`, `proxyFetch`, `aiPost` (SSE `readStream`, `buildPayload`, `streamFallback` retry, `opts.stream`/`opts.onDelta`), `chatComplete` |
| 6531–6778 | analysis history (`HIST_KEY="arrpay2.history.v1"`): R28 — `histVerdictObj`, `saveHistoryEntry` (stores `clues, verdict, imageryDates, terrain, panorama, transcript`; in-place update within 30 min), `restoreHistory` (clues/verdict/transcript), `renderHistory` (`±N m lat, lon`) |
| 6779–7016 | multi-model compare (`runCompareModel`, `renderCompare`, …) |
| 7017–7337 | batch mode (`runBatch`, `batchProcessOne`, `buildBatchReportHtml`, CSV export) |
| 7338–7521 | crop tool |
| 7522–7604 | export + init: JSON export (R28: `transcript`, `panorama`, `imageryTime.custom`/`rels`, `verdict.pano`), listeners, `loadSettings()`, `applyLang()`, `initMap()`, PWA registration |

**State:** one module-level `state` object created in `handleFile()` — `{ file, kind, frames[], meta{}, analysis, duration, width, height, gps, exifDate, activeFrame, candidates[], pins[], perFrame[], consensus[], eachRunning, eachAbort, video, extracting, qa[], qaBusy, compare[], plotMarks[], plotSource, gpsSrc, fieldChecks[], fieldBusy, detailPass, detailBusy, clues, imageryTime, terrain, verdict, verdictBusy, panorama, panoramaBusy, showCircle, transcript, transBusy }`. `map` object holds center/zoom/markers/tiles/layers/jobs. `LANG` holds current language. Other localStorage keys: `geoscope.wb.v1` (Wayback release list cache, 7 days).

**Storage:** `localStorage["geoscope.ai.v1"]` = `{ base, model, key, compare, proxy, trans }` (defaults: `https://api.openai.com/v1`, `gpt-4o`, `""`, `""`, `true`, `whisper-1`); `localStorage["arrpay2.history.v1"]` = array of history entries (R28: each entry may hold `clues, verdict, imageryDates, terrain, panorama, transcript` — panorama data URLs are stripped before saving). Nothing is sent anywhere else; files never leave the browser except the audio upload to the user's own transcription endpoint.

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
  5. **Streaming (R22):** with `opts.stream` + `opts.onDelta` the payload gets `stream:true` (top level for OpenAI-compatible; `anthropicBody(..., {stream:true})` for Anthropic). A `text/event-stream` response is read incrementally by `readStream(res)`: OpenAI `choices[0].delta.content` (also `message.content`/`text` fallbacks), Anthropic `content_block_delta`/`content_block_start`/`message` events, `[DONE]` ignored; an `error` event or a dropped connection rejects with `err.partial = text` (and `retry=false` once text arrived). A JSON response (relay ignored `stream:true`) goes through the normal `handleRes` path. A 400/422 or an empty stream sets `err.streamFallback`; `run()` then sets `streamOn=false`, rebuilds the payload and retries once without streaming. `chatComplete`/per-frame/compare/batch stay non-streaming.
- `proxyUsable()` → `#aiProxy` checked and page protocol is http/https (`file://` never proxies).
- **Audio transcription (R28)** does not go through `aiPost`: `transcribeWav()` POSTs `multipart/form-data` to `normBase(base)+"/audio/transcriptions"` with `Authorization: Bearer <key>` and `model` + `response_format=verbose_json`, falling back to `response_format=json` on a 400 that mentions `response_format|verbose`; on a network error it retries via `proxyRawPost()` → `POST /api/proxy` with `x-upstream-url`, base64 `x-upstream-headers` (Authorization + `Content-Type: multipart/form-data; boundary=…`) and the raw multipart body. Anthropic providers are rejected before upload (`trProvider`) because Anthropic has no transcription endpoint. `TR_MAX_SEC=600`; audio is decoded with `AudioContext.decodeAudioData` → `OfflineAudioContext` mono 16 kHz → `encodeWav16`.
- `fetchModels()` → GET `<base>/models` (Anthropic: strip `/messages` first) direct → proxy fallback; fills `#aiModelSel`, prefers current model → `claude-sonnet-4-6` → `claude-sonnet-4-5`. R22: retries up to 3 attempts on network errors and 408/429/529/5xx (backoff 0.9 s then 2.2 s, honours `Retry-After`, `apiFetchRetry` message in `#apiTestOut`); 401/403/404 fail immediately.
- `syncProviderFields()` — `sk-ant-` key with default/empty base switches base to `https://api.anthropic.com/v1`; model filled with `claude-sonnet-4-6` where appropriate.
- **`healRelayBase(silent)` (round 20)** — if the key is non-empty and **not** `sk-ant-…`, yet requests would go to `api.anthropic.com` (e.g. base = `https://api.anthropic.com/v1`, or default OpenAI base + model `claude`), rewrite `#aiBase` to `RELAY_BASE` (`https://api.xpiki.com/v1`), fix model to `claude-sonnet-4-6` if needed, save, refresh hint, and (when not silent) print `↪ BASE URL was api.anthropic.com but this key isn't an Anthropic key — switched to the relay at https://api.xpiki.com/v1. Press Test connection.` in `#apiTestOut`. Called from `loadSettings()` (fixes saved broken state on page open), `testApiConnection()` and `fetchModels()` (silent). A real `sk-ant-` key is never touched.
- `updateProviderHint()` — `#apiProvHint` shows detected provider + final URL; when a non-`sk-ant-` key would hit `api.anthropic.com` adds `.warn` + `apiProvWarn` (tells the user to press "xpiki relay").
- Presets: `#btnPresetOai` (OpenAI base + gpt-4o), `#btnPresetAnth` (Anthropic base + claude-sonnet-4-6), `#btnPresetRelay` (xpiki relay base + claude-sonnet-4-6, hides model select, runs `testApiConnection()` immediately).

### Worker (`site/_worker.js`, Cloudflare Pages advanced mode)

- `/api/proxy`: OPTIONS → 204; GET/POST only (else 405). **Origin check** against `ALLOWED_ORIGINS` = `https://www.moehtetthar.cv`, `https://moehtetthar.cv`, `https://arrpay2ai.pages.dev` + suffix `.arrpay2ai.pages.dev`; if no `Origin` header, falls back to `Referer`. Upstream URL must be `https:` and hostname in `ALLOWED_HOSTS` (api.xpiki.com, api.aiplus.cyou, api.openai.com, api.anthropic.com, api.deepseek.com, openrouter.ai, api.groq.com, api.mistral.ai, api.together.xyz, api.fireworks.ai, api.x.ai, api.perplexity.ai, api.moonshot.ai/.cn, api.siliconflow.cn, api.cerebras.ai, generativelanguage.googleapis.com, aihubmix.com, api.302.ai, api.302ai.cn, api.laozhang.ai, api.gpt.ge, api.oaipro.com, api.chatanywhere.tech/.com.cn, api.xyhelper.com, api.xty.app) or suffix `.xpiki.com`, `.aiplus.cyou`, `.arrpay2ai.pages.dev`. Decodes `x-upstream-headers` (base64 JSON), strips host/cookie/origin/referer/content-length (keeps `Content-Type` — R28 relies on it for multipart audio uploads), forwards body, `redirect: "follow"`, **150 s AbortController → 504** JSON, returns upstream status/body with `Content-Type` + `Cache-Control: no-store`. Errors: JSON `{error:{message,type:"proxy_error"}}` with 400/403/405/502/504.
- **`/api/geo` (R25)**: GET only, same `requestAllowed` origin/referer check; `type=reverse` (Nominatim reverse, my/en), `type=search` (Nominatim search, optional ±1.5° viewbox bias around `lat/lon`), `type=wiki` (Wikipedia geosearch + extracts, en + my, r 500–10000 m), `type=poi` (Overpass named features within r 200–5000 m, 4 mirrors tried in order, 9 s each, graceful `{items:[],error:"overpass_unavailable"}`); all upstreams send `User-Agent: Arrpay2Ai-GeoCheck/1.0 (https://www.moehtetthar.cv)`.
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

- `DICT.en` and `DICT.my` — **508 keys each**, must stay in parity (same keys, same `{placeholders}`).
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

**Round 22 — 2026-12-22 — "မင်းလိုတာအကောင်းဆုံးဖြစ်အောင် ပြုပြင်တည်ဆောက်ပေးပါ"** (user asked for the best possible improvements; picked the top backlog items).
- **Streaming (SSE):** main analysis and synthesis now stream tokens into `#aiOut` live (blinking caret via `#aiOut.streaming`, status `receiving… N chars` = key `streamingLive`). Implemented inside `aiPost` (`opts.stream`/`opts.onDelta`, `buildPayload`, `readStream`) so it works for OpenAI-compatible relays and native Anthropic, direct or through `/api/proxy`. Automatic fallbacks: relay answers plain JSON → normal path; relay answers 400/422 or streams nothing → retried once without `stream:true`; mid-stream drop after partial text → partial report kept, error shown, no duplicate retry. `anthropicBody` sets `stream:true`.
- **`fetchModels()` retry:** 3 attempts on network/408/429/529/5xx with backoff and `Retry-After`; new key `apiFetchRetry`.
- **No-coordinates next-step row** `#nextSteps` under the report: shown when an analysis or synthesis returns `CANDIDATES_JSON: []`; buttons `#btnNsRetry` (ask again), `#btnNsEach` (frame-by-frame), `#btnNsMore` (video only: `addMoreFrames()` adds the offset frame set, `selectSpread(MAX_AI)` selects an even spread across the new timeline, then re-runs). Hidden on new file, when a run starts, when candidates are found, and during per-frame.
- **Tests committed:** `tests/check_static.py` (JS syntax, i18n key/placeholder parity, `data-i18n` keys exist, no `t` shadowing) and `tests/run_browser_tests.py` (9 headless-Chrome scenarios, 54 checks: 5 streaming cases, fetchModels retry, no-coords flow incl. per-frame + synth, Burmese labels, heal regression). Also renamed the last two harmless `t` locals (`renderFrames`, `parseJsonLoose`) so the checker stays strict. i18n now 349 keys each.
- Results: static PASS; browser 54/54 PASS; deployed **e9ee6f27**; live `www.moehtetthar.cv` = 310,886 bytes, sha256 `c51ae2e9…`, byte-identical to local. Not verified live: streaming against the real relay (no key in this session — the fallback path is covered by mocks) and the video `#btnNsMore` click path (mock suite only covers the image path where the button is hidden).

**Round 23 — 2026-12-22 — screen recording `Screen Recording 2026-12-22 at 1.24.55 PM.mov`** (70 s, 2880×1638: user loads `khin1.mp4`, analyses, zooms the verification map in — the map turns blank dark navy for the rest of the video, the pins pile up in one clump, the cursor readout wanders to `-81.01516, 143.30767` and the centre ends at `-85.05113, 180.00000`).
- **Diagnosis:** extracted frames every 2 s and measured the map panel; blank periods started whenever the view was at zoom ≈18–19 and cleared again after zooming out. Reproduced in headless Chrome: at z19 the tiles load (`naturalWidth 256`) but `style.left` = `1.03e8px`, and every tile's `getBoundingClientRect().left` comes back identical (617 = map's left edge) — **Blink clamps layout coordinates at ~33.5M px**, so all tiles stack at the map's corner while `#mapWorld` is translated by `-103M px`, pushing them out of view. Pins/measure nodes had the same absolute-coordinate problem (the clump seen at 44 s). Secondary finding: Esri World Imagery has no tiles above a location's native zoom (Mandalay stops at z18; topo at z16) and returns a gray “Map data not yet available” tile (2521 B, flat #cccccc) for z19/z20.
- **Fix (map engine):** (1) `#mapWorld` is always `translate(w/2, h/2)`; tiles, `#pinLayer`, measure dots/line/label are positioned at `worldPx − centrePx` (`viewOffsetX()` wraps lng at the antimeridian), so every offset stays within a few hundred px at any zoom; drag transform `translate(w/2 + drag.cx − nx, h/2 + drag.cy − ny)`, `renderMap()` re-centres on pointerup. (2) **Native-zoom probe**: `checkNativeZoom()` loads the centre tile with `crossOrigin`, pixel-tests 8 points against #cccccc, caches blank/real in `map.probeCache`, and steps zoom back (`resolveZoom`, `PROBE_FROM = {sat:17, topo:15, osm:99}`) with the new `maxZoomNotice` message. (3) Tile `onerror` → evict from `map.tiles` + retry twice (`attachTileHandlers`). (4) `showMarkPop`/`positionMarker` wrap-aware too.
- **Test:** new scenario `map_high_zoom_layout` (13 checks: view-relative tile offsets < 4000 px, tiles spread across ≥3 columns, ≥4 in view at z19, pin at centre, drag changes centre + re-centres, probe leaves tiles bounded). It fails 8/13 on the R22 build (offsets `102,938,000`, spread `0`) and passes on R23. Static PASS; 10 scenarios / 67 checks PASS. i18n 350 keys each.
- **Shipped:** deployed `520584cc`; `www.moehtetthar.cv`, `arrpay2ai.pages.dev`, `520584cc.arrpay2ai.pages.dev` all 315,872 bytes sha256 `e2f726ff…` = local. Pushed public + private repos; R22 build kept as `backup/arrpay2ai-2026-12-22-r22.html` / `snapshot/arrpay2ai-2026-12-22-r22.html`.

**Round 24 — 2026-12-22 — "ဇူးမ် လို့မသုံးဘဲ Zoom လို့ပဲ သုံးပေးပါ အခုထက်ပိုပြီး တိကျနိုင်အောင် အသေးစိတ်ကအစ …"**
- Replaced every `ဇူးမ်` with **Zoom** in the Burmese dictionary; overzoom up to native+2 (`MAX_ZOOM=21`, `MAX_OVERZOOM=2`, ×2/×4 CSS upscale, `#mapZoomLvl` badge, credit "upscaled ×2", `overzoomNote`); anchor-preserving wheel/double-click zoom (`setZoom(z, anchorX, anchorY)`); keyboard pan/zoom on focusable `#mapView`; centre crosshair + DMS readout; 6-decimal coordinates in every chip/pin/report/export; measure/sun/elevation precision raised; prompt asks for the exact spot to 5–6 decimals. Test `map_zoom_precision` (11 checks). Shipped with R25.

**Round 25 — 2026-12-22 — screenshot of the AI's "ကန့်သတ်ချက်များ" + `Map2.mov` (279 s) — "အဲ့ကန့်သတ်ချက်တွေကို ကျော်လွှားနိုင်အောင်ထိ အကောင်းဆုံးဖန်တီးပေးပါ"**
- The screenshot listed: (1) no EXIF GPS, (2) 576×1024 frames — can't read signs/plates/landmarks, (3) scene only inside a flower farm — no roads/infrastructure, (4) person/clothing/basket clues too weak, (5) **the AI cannot browse the internet, map database or satellite imagery to cross-check candidate farms**.
- Answers built: **Field check** — `/api/geo` (worker: reverse, search, wiki, poi) + `snapshotAround()` (z13 context + z18 detail Esri imagery, crosshair, scale bar, m/px, north-up) + 1–2 frames + previous analysis → vision model → `FIELD_JSON` verdict card with evidence/mismatches and a refined-coordinate button. **Detail reading** — 4 overlapping 2× sharpened crops per frame → `DETAIL_JSON` card (signs/script/plates/landmarks/clothing). **Metadata** — EXIF DateTimeOriginal, XMP GPS/date, MP4/MOV ISO-6709 `©xyz` + creationdate. Prompt rule now describes the Field check instead of claiming maps are unreachable. `doSearch` uses `/api/geo?type=search` with map-centre bias. `sw.js` skips `/api/*` (`CACHE` v2).
- Tests: static PASS (incl. worker checks); 13 scenarios / 105 checks PASS. Deployed `bfa8d540`; live 374,592 bytes sha256 `ceea5ccd…`. Live worker verified: reverse (Burmese address at Pyin Oo Lwin), wiki, poi, search, 403 without Referer.

**Round 26 — 2026-12-22 — `Screen Recording 2026-12-22 at 3.11.43 PM.mov` (70 s) — "အကောင်းဆုံးဖြစ်အောင် မင်းလုပ်နိုင်သမျှ အသေးစိတ်ကအစ စမ်းသပ်စစ်ဆေးအတည်ပြုပြီးလုပ်ပေးနော်"**
- The recording showed the satellite map blank navy for long stretches while zooming around Mandalay/Pyin Oo Lwin ("Zoom 8" navy with pins, "Zoom 21" navy, "Zoom 7" navy, "Zoom 12" partial tile). Extracted frames (`/tmp/rec3`) and rebuilt the failure chain: per-event wheel zoom raced to z21; z20/z21 requests hit Esri "Map data not yet available"; tiles were removed synchronously on zoom; labels unbounded; no loading UI.
- Rewrote the tile engine (see HANDOFF §1 lines 2412–2952 and §5): wheel-delta accumulation, centre-first queue ≤8 concurrent with backoff retries, `#mapPrev` ghost layer, provider zoom caps + optimistic z18 grid + 7 s probe (no z20/z21 requests), debounced labels, `#mapLoad` chip. Headless repro `/tmp/mapbug/repro2.html`: 30 small wheel events → Zoom 16 (old code: Zoom 20 ×4); notch → Zoom 17 with ghost; storm → `Zoom 20 · ×4`, zero bad tile requests, no JS errors.
- Test: `map_wheel_ghost_caps` (11 checks) → 14 scenarios / 116 checks PASS. Deployed `586ce6ee`; live sha256 `e1b0b26d…`.

**Round 27 — 2026-12-22 — long Burmese post about AI geolocation (GPT-6.3 "Astra" geolocating a Kanbalu PDF drone video from caption + speech/background audio + 2017/2024/2026 satellite imagery + Copernicus DEM, accuracy circle, "limits on accuracy") + 3 screenshots — "အဲ့လိုမျိုးလေ သေချာစစ်ဆေးပြီး location ကို ဖော်ပြပေးနိုင်အောင် အသေးစိတ်လုပ်ပေးနော်"**
- Built the Astra-style pipeline in the app: clue box (`#clues`), imagery over time via Esri Wayback + acquisition metadata (`imageryTimeAt`, `#btnImageryTime`), terrain horizon via Copernicus DEM / Open-Meteo (`terrainProfile`, `#btnTerrain`), Field check upgraded to send both + clues, and the final **Location verdict** (`runVerdict`, `#btnVerdict`) producing coordinates, `±N m` accuracy radius, confidence, why-best, pass/partial/fail checks, limits and next steps, with an accuracy-circle satellite snapshot; all of it exported to JSON and HTML/PDF/text reports.
- Verified live (real Wayback + Open-Meteo + Esri tiles, AI mocked, `/tmp/live27.py`): at the Astra report's own coordinates (23.21762, 95.78187 = Hlwe Seik, Kanbalu) imagery over time returned 2017-10-04 (z17), 2019-08-07 (z17), 2026-01-23 (z18, src 0.31 m) — the 2026 date matches the report; terrain at bearing 120° gave 0.35° @ 1.49 km, ground 209 m; verdict snapshot rendered the ±25 m circle; reverse geocode returned "ရွှေဘို - မြစ်ကြီးနား လမ်း, စပါယ်နံ့သာ, ကန့်ဘလူမြို့နယ်…" (Shwebo–Myitkyina Road, Hlwe Seik area).
- Tests: static PASS (466 keys each); new `astra_verification` scenario (22 checks) → 15 scenarios / 138 checks PASS. Deployed `0cf3d777`; live 462,665 bytes sha256 `1055b310…`. Backups: R25 → `-r25.html`, R26 → `-r26.html`; new snapshot is `arrpay2ai-2026-12-22.html`.

**Round 28 — 2026-12-22 — "App က အသံကို ကိုယ်တိုင် နားမထောင်နိုင်သေးရင် နောက်လိုတာတွေအကုန် ထပ်ပြင်ဆင်ပြီးအကောင်းဆုံးလုပ်ပေးပါအုံး"**
- Since the app cannot hear audio by itself, implemented every remaining R27 follow-up:
  - **Audio transcription**: `#btnTranscribe` / `#btnAudioFile` → decode in-browser to 16 kHz mono WAV → multipart POST to `<base>/audio/transcriptions` (`whisper-1` default, editable in settings as `#aiTransModel`) with `verbose_json` → `json` fallback and `/api/proxy` multipart fallback → transcript appended to the clues box (`state.transcript`, saved to history). Anthropic providers rejected (no endpoint); 10-minute cap; seconds formatted with one decimal under 10 s.
  - **Imagery date picker + swipe compare**: From/To release selects in `#timeWrap` (auto spread or two chosen Wayback releases), per-shot 512 px images, and a draggable before/after swipe widget with date labels and a range slider; `itDedupe` note when two releases share an acquisition date.
  - **360° horizon panorama**: `#btnPano` → 12 bearings × 50 samples (600 Copernicus DEM points in 6 × 100-point Open-Meteo requests) → 720×300 chart + highest/lowest/mean/ground stats; also computed for the verdict's best candidate, sent to the model, shown in the verdict card and included in reports/JSON.
  - **Live-map accuracy circle**: "Show ± area on map" in the verdict card toggles a circle at the verdict point sized by `precisionM / metersPerPixel` and zooms so it is ≈60 px radius, labelled `±N m`.
  - **History**: saves clues, verdict, imagery dates, terrain, panorama stats and transcript; top entry updates in place within 30 min; restoring brings clues + verdict (+ transcript) back; import sanitises the new fields; history list shows `±N m lat, lon`.
- Verification: static PASS (508 keys each); new `astra_extras` scenario (28 checks) → **16 scenarios / 166 checks PASS**. Real-video test with ffmpeg-made 2 s `.mp4`/`.mov` → 64,461-byte WAV decoded and uploaded. Live run (`/tmp/live28.py`, real Wayback/Open-Meteo/Esri, AI mocked): 201 release options; custom 2018-12-14 + 2026-01-23 two-panel strip + swipe; 360° panorama at 23.21762, 95.78187 → 3.30° @ 300° NW · 3.88 km, ground 208 m; verdict with panorama; live circle 91.1 px `±25 m`; full-page screenshot visually checked. Deployed `599e9b1c`; live 514,399 bytes sha256 `45d7be37…` on www + pages.dev + preview. Backup rotated: R27 → `arrpay2ai-2026-12-22-r27.html`.
---

## PART H — How to edit, test, deploy

### Edit loop
1. Edit `geoscope.html` in the workspace (or `index.html` in the repo). Keep it a single file; no build step.
2. Static checks: `python3 tests/check_static.py` — JS syntax (`node --check`), i18n key + `{placeholder}` parity, `data-i18n` keys exist, no local `var t =` shadowing.
3. Browser tests: `python3 tests/run_browser_tests.py --app geoscope.html` — 16 scenarios / 166 checks in headless Chrome (streaming, retry, next steps, Burmese, heal regression, high-zoom map layout, zoom precision/overzoom, field check + detail pass, XMP GPS, wheel/ghost/caps, astra verification, astra extras: transcription/date picker/swipe/panorama/accuracy circle/history). Add a scenario to `tests/run_browser_tests.py` when adding a feature.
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
6. From R22 the harness scripts live in the repo: `tests/check_static.py` and `tests/run_browser_tests.py` (they build pages, serve them on an in-process http server and run Chrome themselves — no background server needed).

> `/tmp` is wiped between sessions — the old `mk_r16…` scripts are gone; use `tests/` instead.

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
- Keep `index.html`, `site/index.html`, and `backup/arrpay2ai-YYYY-MM-DD.html` in sync (sha256 `c1838751…` = 2026-12-19 snapshot; `b1aa5aaa…` = R20/R21; `c51ae2e9…` = R22 `-r22.html`; `e2f726ff…` = R23 `-r23.html`; `ceea5ccd…` = R25 `-r25.html`; `e1b0b26d…` = R26 `-r26.html`; `1055b310…` = R27 `-r27.html`; `45d7be37…` = R28, current — recompute after edits).
- Streaming: `readStream` parses SSE by line and must cope with chunk boundaries mid-line (it buffers `buf` and only consumes complete lines, flushing a trailing `data:` line at the end). Never retry after partial text. `streamFallback` is only set while nothing has been received.
- Map: never write absolute world pixels into DOM `style.left/top` — browsers clamp layout coordinates at ~33.5M px and the map goes blank past zoom ~17 (see Round 23). Keep everything view-relative via `viewOffsetX()` / `− centre`. Esri's gray placeholder tile appears above each area's native zoom; the probe (`checkNativeZoom`) handles it — don't remove it or z19 in Mandalay shows “Map data not yet available”.
- **R24 overzoom**: `renderMap()` uses `tz = max(nativeTileZoom(z), z−2)` and `sc = 2^(z−tz)`; tile keys include `tz` (`layer:tz/x/y`) so upscaled tiles never collide; at zoom 19 Mandalay shows `Zoom 19 · ×2` from z18 tiles, zoom 20 → `×4`.
- **R25**: `/api/geo` must be skipped by `sw.js` (live data). Field check's satellite images come from Esri tiles via `new Image()` (real network in tests) — if tiles fail the check still runs with frames + map facts only. Nominatim reverse/wiki work as direct fallbacks, Overpass POI needs the worker.
- **R26**: never request z20/z21 from Esri World Imagery (blank placeholder tiles); `nativeTileZoom` caps per provider and assumes z18 until the z19 probe proves it blank. Keep the ghost layer (`#mapPrev`) when changing zoom grid; drop it when settled (`maybeDropPrev`) or after the 5 s fallback timer. Wheel zoom must go through the accumulator in `bindMapEvents` — a plain per-event zoom races on trackpads.
- **R27**: Wayback tiles 301-redirect to a lowercase path but keep `Access-Control-Allow-Origin: *`; older releases (2017) have no z18 tiles around Mandalay → z17 fallback crops half the pixel window to keep the same ground extent. Acquisition dates come from the metadata service (`SRC_DATE`), not the release title, and can be years older than the release. Open-Meteo elevation takes 100 points per GET. The verdict snapshot's accuracy circle is the 8th parameter of `snapshotAround`; `v.snapTried` stops a failed snapshot from re-rendering forever. In tests, `astra_verification` swaps `window.Image` `src` for data URLs on tile hosts to stay offline.
- **R28**: transcription must send the multipart `Content-Type` (with boundary) as a forwarded header through `/api/proxy` — the worker strips only host/cookie/origin/referer/content-length; `transcribeWav`'s `done()` once-guard matters because a parse throw must go to the `json` fallback instead of escaping as an unhandled rejection. Headless Chrome needs `--autoplay-policy=no-user-gesture-required` for `decodeAudioData` on video containers (real-time CDP runs); mocked tests use an in-memory WAV. `wbConfig` must dedupe concurrent callers (`wbPending`) — `renderImageryTime` → `populateItDates` and `runImageryTime` can both call it before the first fetch resolves (`astra_verification` asserts `cfg === 1`). Two Wayback releases can share one `SRC_DATE` → the swipe widget falls back to the `itDedupe` note. Never store the panorama data URL in history (`histVerdictObj` blanks `pano.url`). `panoramaAt` must request elevation in chunks of 100 points (Open-Meteo limit). `fmtSecs()` prints one decimal under 10 s (0.3 s, not "0 s").
- **R28 test note**: `astra_extras` scenario JS is a raw Python string — write `\u` sequences literally in the JS (no Python escapes), and use `__uploadImage`/`__mock`/`__wait`/`__check`/`__finish` helpers already defined by the harness; `__sleep` is not predefined.

---

## PART J — Backlog / ideas for the next session

Done in round 22: SSE streaming for long analyses, `fetchModels()` retry, "no coordinates" one-click next steps, harness tests committed under `tests/`.
Done in round 23: high-zoom blank map fixed (view-relative map coordinates), native-zoom probe with auto step-back + notice, tile retry, `map_high_zoom_layout` test.
Done in round 27: clue box, imagery over time (Esri Wayback + acquisition metadata), terrain horizon (Copernicus DEM), Field check upgraded, Location verdict with accuracy circle, reports/JSON.
Done in round 28: audio transcription (Whisper-compatible endpoint, multipart via `/api/proxy`), imagery date picker + swipe compare, 360° horizon panorama (+ in verdict), live-map accuracy circle toggle, history persists clues/verdict/imagery dates/terrain/panorama/transcript, reports/JSON updated, `astra_extras` test (28 checks).

Still open:
- Live-verify streaming against the real xpiki relay (no key available in this session): open DevTools → Network → the `/api/proxy` or `/chat/completions` response should be `text/event-stream` and the report should fill in progressively. If the relay buffers or rejects `stream:true`, the fallback already covers it (no error, just a non-streamed answer).
- Live-verify transcription against a real Whisper-compatible endpoint (OpenAI/Groq); this session verified decode + multipart + proxy fallback with a mock and real mp4/mov files.
- Real-video CDP test for `#btnNsMore` (add more frames → even-spread selection → re-analyze); the mocked suite covers only the image path where the button is hidden.
- Let the user manage the proxy host allowlist at runtime (KV/config) instead of editing `_worker.js`.
- Separate transcription endpoint/key setting (today it reuses BASE URL + API KEY); on-device transcription (whisper.cpp/WASM) to avoid sending audio to a third party.
- Optional Thai / Chinese UI dictionaries (DICT structure is ready).
- Replace Esri tiles if licensing requires it.
- Map polish: pinch-zoom on touch (only wheel + buttons today), animated `flyTo`.
- Streaming for follow-up Q&A / per-frame / compare (they still use plain JSON requests; `aiPost` already supports it, only the call sites need `opts.stream` + UI handling).
- Field check: let the user choose which candidates to check; persist field checks in history entries (verdict is stored, `state.fieldChecks` is not); optional street-level imagery source.
- Overpass free mirrors are unreliable — consider caching POI lookups or a single stable mirror.
- Wire the unused i18n keys `itPickHint` / `trDecode` (or drop them); let the swipe widget work on the verdict/field-check imagery strip too; panorama could overlay the video's own horizon or accept a bearing range.

---

## PART K — Security & housekeeping

- **Secrets that were shared in chat and should be rotated:** the Cloudflare API token (`cfut_…`) and the relay API key (`sk-qZOa…`). They are NOT stored in any repo or in the site code — only in the user's browser `localStorage` and in this chat history.
- The proxy Worker only accepts requests whose `Origin`/`Referer` is this site, only forwards to https upstreams on its allowlist, forwards the key only to that upstream for that request, logs/stores nothing. The key still passes through Cloudflare's Worker in memory during the request — the UI checkbox label says so.
- After any change: update local backups (`backup/arrpay2ai-YYYY-MM-DD.html` + zip of `site/`), push the public repo (`index.html`, `site/`, `backup/`, `tests/`, docs) and the private backup repo (`snapshot/`), and keep `HANDOFF.md` / `PROJECT_CONTEXT.md` line numbers and round log current.
- Wrangler OAuth login (account `80cfd72a9ccdc5239644034dcf22f0ea`, email `moehtetthar30@gmail.com`) is stored on this Mac, so `npx wrangler@latest pages deploy` works without an env token; still never commit tokens.
