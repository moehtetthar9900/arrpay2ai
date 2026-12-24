# Arrpay2 Ai

**မြန်မာ အနှစ်ချုပ်:** ဗီဒီယို သို့မဟုတ် ဓာတ်ပုံတစ်ခုကို တင်လိုက်ရင် ဘယ်နေရာမှာ ရိုက်ထားလဲဆိုတာ ခန့်မှန်းဖို့ ကူညီတဲ့ single-file OSINT workbench ဖြစ်ပါတယ်။ ဖိုင်တွေက သင့်စက်ပေါ်မှာသာ ရှိပြီး frame ထုတ်ခြင်း၊ metadata/EXIF စစ်ခြင်း၊ AI vision ခွဲခြမ်းစိတ်ဖြာခြင်း၊ ဂြိုဟ်တုမြေပုံပေါ် စစ်ဆေးခြင်း၊ နေရောင်အရိပ် တွက်ချက်ခြင်း၊ တိုင်းတာခြင်း၊ report/PDF ထုတ်ခြင်း အားလုံး browser ထဲမှာပဲ လုပ်ဆောင်ပါတယ်။

**Live site:** https://www.moehtetthar.cv (Cloudflare Pages project `arrpay2ai`, custom domain `www.moehtetthar.cv` → CNAME `arrpay2ai.pages.dev`)

**Latest snapshot:** 2026-12-24 (round 29 + footer removal) · deployment `584d1f64` · `index.html` = 537,893 bytes · 7,968 lines · 530 i18n keys per language

**For the next AI / next developer:** read **[`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md)** first (full project + conversation context, user preferences, provider/proxy details, round-by-round history, test playbook), then **[`HANDOFF.md`](HANDOFF.md)** (code map with line numbers, gotchas).

---

## What it is

A local-first, single-file web app for estimating **where a video or photo was taken**.

Upload a file → the app pulls frames, reads metadata/EXIF GPS, sends selected frames to a vision model you configure, then lets you verify candidates on a satellite map with sun/shadow, distance measurement, pins, per-frame plotting and printable reports.

Everything runs in the browser. The only network traffic is: map tiles (including daily NASA GIBS HLS imagery), a geocoding lookup, an elevation lookup, and the AI endpoint **you** configure (through the site's own Cloudflare Worker proxy when a provider blocks browser CORS).

## Features

| Area | What it does |
|---|---|
| Input | Drag & drop image or video (mp4/webm/mov…), 12 frames extracted by default, up to 48 with "More frames" |
| Metadata | File facts + EXIF GPS parser + capture date guess from filename |
| AI analysis | OpenAI-compatible `/chat/completions`, native Anthropic Messages API (`sk-ant-…`), or third-party relays — model auto-detection, retries, "Test connection", "Fetch models" dropdown (with retry on 5xx/429/network), **live streaming** of the report as tokens arrive (auto-falls back to a plain request if the relay ignores or rejects `stream:true`) |
| CORS proxy | Same-origin `/api/proxy` (Cloudflare Worker in `site/_worker.js`) used automatically when a provider blocks browser requests — host + origin allowlists, nothing stored |
| Per-frame | "Analyze frame by frame" table, per-frame candidates, consensus clustering, plot frames on the map with a clickable popup |
| Compare | Multi-model comparison with consensus and "use this result" |
| Follow-up Q&A | Ask the model about the frames, answers with optional coordinates |
| History | Analyses saved in `localStorage`, restore / delete / export / import · **round 28:** entries also store clues, the Location verdict, imagery dates, terrain, panorama stats and transcript; restoring brings clues + verdict (+ transcript) back; top entry updates in place within 30 min · **round 29:** also stores the recent NASA HLS date (`hlsDate`) |
| Map | Esri World Imagery / Topo / OSM tiles, place search (Nominatim), elevation (Open-Meteo), fit bounds, zoom, labels overlay, satellite snapshot to canvas · **stays sharp at any zoom** (view-relative tile layout; provider zoom caps so blank tiles are never requested; previous zoom stays visible as a ghost layer while the new zoom loads; centre-first queue with retries; loading chip; trackpad wheel accumulation) · **round 29:** new layer **Recent satellite (NASA HLS)** — daily true-color 30 m Harmonized Landsat/Sentinel-2 imagery, z12 tiles with `Zoom 14 · ×4` overzoom and the acquisition date in the credit |
| Verification pipeline (R25–R29) | **Field check** (satellite context + detail, reverse geocode, Wikipedia, nearby OSM features, same-area imagery over time, terrain horizon, clues → `FIELD_JSON` verdict card with evidence/mismatches and refined spot) · **Read details** (4 × 2× sharpened crops → signs, plates, landmarks) · **Imagery over time** (up to 4 Esri Wayback dates with real acquisition dates from Esri metadata; **round 28:** pick From/To releases + drag a before/after **swipe** between two dates; **round 29:** a freshness line shows the Esri newest release vs newest acquisition vs today, and a **Recent satellite — NASA HLS** panel loads daily 30 m true-color images up to the newest date with data — pick from up to 4 recent dates, see it on the map) · **Terrain horizon** (Copernicus DEM 90 m skyline profile along a bearing; **round 28:** 360° horizon panorama — 12 bearings, highest/lowest/mean skyline) · **Clue box** (caption, speech, background sounds, on-screen text; **round 28:** transcribe the video/audio file to text with a Whisper-compatible endpoint) · **Location verdict** (best coordinates, ± accuracy radius with circle snapshot, confidence, why-best, pass/partial/fail checks, limits on accuracy, next steps; **round 28:** 360° panorama for the best candidate + "Show ± area on map" live-map accuracy circle; **round 29:** recent NASA HLS image of the best candidate + prompt line — added to HTML/PDF/text/JSON reports) |
| Tools | Distance & bearing measure (haversine), coordinate parser (lat/lon, Google Maps links, DMS), sun elevation / azimuth / shadow direction & ratio, crop tool, frame overlay opacity |
| Reports | Printable report (PDF via print), HTML report download, plain-text copy, JSON/CSV export, batch mode with combined batch report |
| UX | English default + EN/မြန်မာ toggle, click-only "i" tooltips, glassmorphism lavender/periwinkle/peach design, PWA (installable, offline shell), custom 404, OG/Twitter meta |
| No-coordinates help | When the model answers `CANDIDATES_JSON: []`, a next-step row offers **Ask again**, **Analyze frame by frame**, and (for videos with room) **Add more frames & re-analyze** — which adds an offset set of frames, selects an even spread and re-runs |

## Repo layout

```
index.html                     ← THE APP. Single self-contained file (~538 KB, ~7,968 lines).
site/                          ← deploy directory (exactly what gets uploaded to Cloudflare Pages)
  index.html                   ← identical copy of the root index.html
  _worker.js                   ← Cloudflare Pages advanced-mode Worker: /api/proxy + /api/geo (reverse, search, wiki, poi) + static asset fallback
  sw.js                        ← service worker (offline app shell, GET only, skips /api/*)
  _headers                     ← security + cache headers
  404.html  site.webmanifest  favicon.svg  favicon-32.png  apple-touch-icon.png  icon-512.png  og-image.png
backup/
  arrpay2ai-2026-12-22.html    ← current backup of the single-file app (537,893 bytes, round 29 + footer removal, sha256 71eaed94…)
  arrpay2ai-2026-12-22-r28.html ← round 28 backup (514,399 bytes, transcription / swipe / panorama / accuracy circle, sha256 45d7be37…)
  arrpay2ai-2026-12-22-r27.html ← round 27 backup (462,665 bytes, Astra verification pipeline, sha256 1055b310…)
  arrpay2ai-2026-12-22-r26.html ← round 26 backup (386,098 bytes, map tile engine rewrite, sha256 e1b0b26d…)
  arrpay2ai-2026-12-22-r25.html ← round 25 backup (374,592 bytes, field check + detail reading, sha256 ceea5ccd…)
  arrpay2ai-2026-12-22-r23.html ← round 23 backup (315,872 bytes, sha256 e2f726ff…)
  arrpay2ai-2026-12-22-r22.html ← round 22 backup (310,886 bytes)
  arrpay2ai-2026-12-19.html    ← older backup (297,860 bytes)
  arrpay2ai-site-2026-12-22.zip ← zip of the deploy dir (603,884 bytes, round 29 + footer removal)
PROJECT_CONTEXT.md             ← full project + conversation context for the next AI (start here)
HANDOFF.md                     ← technical code map, provider/proxy logic, test playbook, gotchas
tests/
  check_static.py              ← JS syntax + i18n parity/placeholders + data-i18n usage + no `t` shadowing + worker syntax & /api/geo contract
  run_browser_tests.py         ← 17 headless-Chrome scenarios (190 checks): streaming, retries, next steps, Burmese, heal regression, high-zoom map layout, zoom precision/overzoom, field check + detail pass, XMP GPS, wheel/ghost/caps, Astra-style verification (imagery over time + terrain horizon + verdict), round-28 extras (audio transcription, imagery date picker + swipe, 360° panorama, live accuracy circle, history clues/verdict), round-29 recent satellite (NASA HLS freshness line, panel + date picker, HLS map layer, verdict/reports/JSON/history)
```

## Run locally

No build step, no dependencies.

```bash
# simplest — just open the file
open index.html

# or serve it (needed if you want the service worker / /api/proxy to behave like production)
python3 -m http.server 8080
# → http://127.0.0.1:8080/index.html
```

Run the checks before deploying (no dependencies beyond Python 3 and Chrome):

```bash
python3 tests/check_static.py          # syntax + i18n parity + `t` shadowing
python3 tests/run_browser_tests.py --app geoscope.html   # headless Chrome scenarios, mocked fetch (17 scenarios / 190 checks)
```

To test the Worker proxy locally:

```bash
npx wrangler@latest pages dev ./site --port 8788
```

## Deploy

```bash
# 1. keep the deploy copy in sync
cp index.html site/index.html

# 2. upload site/ to Cloudflare Pages (project: arrpay2ai, branch: main)
CI=true CLOUDFLARE_API_TOKEN=<token> CLOUDFLARE_ACCOUNT_ID=<account-id> \
  npx --yes wrangler@latest pages deploy ./site \
  --project-name=arrpay2ai --branch=main --commit-dirty=true \
  --commit-message="<what changed>"
```

- `site/_worker.js` puts the Pages project in **advanced mode** (Worker handles requests, static files still served via `env.ASSETS.fetch`). Never delete it while the app still relies on `/api/proxy`.
- The custom domain `www.moehtetthar.cv` is a CNAME to `arrpay2ai.pages.dev`; every deployment goes live on it immediately.
- Tokens/keys are **never** stored in this repo. The Cloudflare API token and AI keys were shared in chat at some point — rotate them if they haven't been rotated yet.

## Using the AI settings

1. Open **API settings**.
2. **BASE URL** — e.g. `https://api.openai.com/v1`, `https://api.anthropic.com/v1`, or a relay's `/v1` address (for this project: `https://api.xpiki.com/v1`).
3. **API KEY** — paste your key (kept only in this browser's `localStorage`).
4. **Fetch models** → pick a model from the dropdown (or type one).
5. **Test connection** → expect `✓ Connected · <model> · <time> · routed via site proxy — OK` when the proxy was needed.
6. Keep **"Use this site's proxy if the provider blocks browser requests (CORS)"** checked unless you don't want that fallback.

Shortcuts:
- **xpiki relay** button — fills BASE URL `https://api.xpiki.com/v1` + MODEL `claude-sonnet-4-6` and runs Test connection in one click.
- **Auto-heal** — if a non-`sk-ant-…` key (a relay key) would be sent to `api.anthropic.com` (which always rejects it with `invalid x-api-key`), the app automatically switches BASE URL to the relay `https://api.xpiki.com/v1` on load / on Test connection and shows a note. Real `sk-ant-` keys are never touched.
- **Warning** — a relay key aimed at `api.anthropic.com` shows an amber warning under the fields explaining what to do.
- **Streaming** — the main analysis and the synthesis stream the answer live (status line shows `receiving… N chars`). If the relay ignores `stream:true` and answers plain JSON, or rejects it with 400/422, the app transparently retries without streaming — nothing to configure.
- **No coordinates?** — if the model answers `CANDIDATES_JSON: []`, use the row under the report: **Ask again**, **Analyze frame by frame**, or **Add more frames & re-analyze** (video only).
- **Zooming the map** — the verification map renders at every zoom level; where the tile provider has no sharper imagery for that spot the app stops one level earlier and shows a short notice instead of gray placeholder tiles.
- **Verifying a location like a report** — (1) optionally paste the post caption, spoken words and background sounds into **Caption, speech & background clues** — or press **Transcribe** (for the loaded video) / **Audio file** to let a Whisper-compatible endpoint (`whisper-1` by default, editable in API settings) turn the speech into text — it is appended to the clues box and can be edited; (2) run **Analyze selected frames**; (3) run **Field check** (it also pulls same-area imagery over time and a terrain horizon profile for each candidate); (4) optionally run **Imagery over time** (choose From/To releases, then drag the swipe slider between two dates), **Terrain horizon**, or **360° panorama** on the map yourself; (5) press **Location verdict** — you get the best coordinates, an estimated accuracy radius (± m) drawn as a dashed circle on a satellite snapshot, a 360° horizon panorama of the best candidate, confidence, why it is the best match, which checks passed, the limits on accuracy and what would confirm or reject it. **Show ± area on map** draws the accuracy circle on the live map too.
- **Map data looks old?** — Esri World Imagery is not re-flown everywhere; the **Imagery over time** panel tells you when Esri's newest image for this spot was actually taken. For newer dates, use **Recent satellite — NASA HLS** (daily 30 m true-color Landsat 8/9 + Sentinel-2, newest date with data is usually 3–5 days before today; blank days are skipped automatically), pick one of the up-to-4 dates, and press **Show on map** — or choose **Recent satellite (NASA HLS)** in the map's layer dropdown. 30 m is much coarser than Esri's detail imagery: use HLS to see *when* something changed, Esri to see *what*.
- **Audio transcription notes** — the audio is decoded in the browser to 16 kHz mono WAV (first 10 minutes) and uploaded only to the endpoint you configured (`<BASE URL>/audio/transcriptions`); it needs an OpenAI-compatible speech-to-text model such as `whisper-1` (OpenAI, Groq, …). Anthropic endpoints have no transcription API, so the app tells you instead of failing silently. If the provider blocks browser CORS, the upload goes through the site's `/api/proxy` like other requests.

## Credits

Map tiles © Esri (World Imagery, World Topo Map, Reference labels, Wayback releases + acquisition metadata), © OpenStreetMap contributors and **NASA GIBS HLS** (Harmonized Landsat 8/9 + Sentinel-2, 30 m, daily true-color — `HLS_S30_Nadir_BRDF_Adjusted_Reflectance`) · geocoding by Nominatim · elevation, terrain horizon & 360° panorama by Open-Meteo (Copernicus DEM GLO-90) · place/wikipedia data via Wikipedia & Overpass · audio transcription by any Whisper-compatible `/audio/transcriptions` endpoint you configure · AI by whatever endpoint you configure.
