#!/usr/bin/env python3
"""Headless-Chrome regression tests for Arrpay2 Ai.

Builds one test page per scenario from the app HTML (index.html or
geoscope.html), serves them over http on 127.0.0.1, runs Google Chrome
--headless=new --dump-dom for each scenario, and prints PASS/FAIL per check.

Covers (round 22):
  stream_openai_direct   SSE streaming on an OpenAI-compatible relay
  stream_anthropic_proxy SSE streaming through /api/proxy (Anthropic format)
  stream_ignored_json    relay answers plain JSON although stream:true was sent
  stream_400_fallback    relay rejects stream:true with 400 -> retried without it
  stream_partial_error   stream drops mid-answer -> partial report kept, error shown
  fetch_models_retry     GET /models retries 502/429 then succeeds
  no_coords_next_steps   CANDIDATES_JSON: [] -> next-step buttons, retry, per-frame, synth
  burmese_next_steps     Burmese UI strings for the next-step row
  heal_relay_regression  healRelayBase on load + Test connection via proxy
  map_high_zoom_layout   round 23: tiles/pins stay view-relative at zoom 19 (no
                         layout-coordinate clamp -> blank map), drag + zoom ok
  map_zoom_precision     round 24: 6-decimal + DMS readouts, Zoom badge, keyboard
                         pan/zoom, double-click zoom, overzoom x2/x4 notice
  field_check_pipeline   round 25: /api/geo lookups + satellite snapshots sent to
                         the model, verdict card, refined coordinates applied;
                         detail pass sends 4 x 2x enlarged sharpened crops
  xmp_gps_metadata       round 25: GPS + date read from an XMP APP1 segment
  map_wheel_ghost_caps   round 26: trackpad wheel events are accumulated (no zoom
                         storm), old tiles stay as a scaled ghost layer while the
                         new zoom loads, no z20/z21 tile requests, loading chip
  astra_verification     round 27: clues box, imagery over time (Esri Wayback with
                         real SRC_DATE metadata), terrain horizon (Copernicus DEM
                         via Open-Meteo), field check carrying all of them, and
                         the final Location verdict (coords, ± radius, checks,
                         limits) with accuracy-circle snapshot
  astra_extras           round 28: audio transcription (WAV decode -> 16 kHz mono
                         multipart upload -> clues, verbose_json fallback), imagery
                         date picker (From/To) + swipe compare slider, 360° horizon
                         panorama (+ in verdict card/request), accuracy circle on
                         the live map, history storing clues + verdict and restoring
  recent_hls             round 29: Esri freshness line, NASA GIBS HLS recent
                         satellite panel (date probing, blank-tile skipping, date
                         picker, compose), "Recent satellite (NASA HLS)" map layer
                         (z12 cap + overzoom, credit, layer switch), HLS in verdict
                         request/card, reports, JSON export and history
  auth_gate              round 30: Firebase (Google) sign-in gate — app locked on
                         load, new account -> pending member doc, polling picks up
                         blocked/approved, auto-unlock, account chip, Bearer token
  auth_admin             round 30: admin email unlocks at once, expired ID token
                         refreshed via securetoken, member panel (counts, rows,
                         Admin badge, approve/block PATCH, add Gmail, invalid
                         input, existing member, Burmese strings, Esc/Close)
  auth_signout           round 30: Sign out clears the session, reloads and
                         locks the app again
  auth_direct            round 30: direct Firebase Auth SDK sign-in (popup) —
                         secondary app geoDirect, Persistence.NONE, SDK signed
                         out after reading tokens; popup closed by the user ->
                         no broker fallback; unauthorized-domain -> broker
                         popup fallback and token accepted
  auth_lines             round 30 follow-up: every gate / member-panel text is
                         one sentence per line (white-space: pre-line) — my/en
                         title, subtitle, footnote, pending/blocked bodies,
                         panel subtitle + note each render exactly as many visual
                         lines as explicit lines (no soft wrap, no overflow)

Usage: python3 tests/run_browser_tests.py [--app PATH] [--only NAME]
Exit code 0 only when every scenario passes.
"""
import argparse
import html as html_mod
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from functools import partial

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

SHARED_JS = r"""
<script>
window.__jserr = [];
window.addEventListener("error", function(e){ window.__jserr.push(String((e && e.message) || e)); });
window.addEventListener("unhandledrejection", function(e){ window.__jserr.push("rej:" + String((e.reason && e.reason.message) || e.reason)); });
window.__log = [];
var __realFetch = window.fetch.bind(window);
window.fetch = function(url, opts){
  url = String(url); opts = opts || {};
  window.__log.push({ url: url, method: opts.method || "GET", body: opts.body ? String(opts.body) : "" });
  if(window.__mock) return window.__mock(url, opts);
  return __realFetch(url, opts);
};
window.__json = function(obj, status, extraHeaders){
  var h = { "Content-Type": "application/json" };
  if(extraHeaders) Object.keys(extraHeaders).forEach(function(k){ h[k] = extraHeaders[k]; });
  return new Response(JSON.stringify(obj), { status: status || 200, headers: h });
};
window.__sse = function(chunks, opt){
  opt = opt || {};
  var enc = new TextEncoder();
  var stream = new ReadableStream({
    start: function(ctrl){
      var i = 0;
      function step(){
        if(opt.failAt !== undefined && opt.failAt === i){ ctrl.error(new Error(opt.failMsg || "connection dropped")); return; }
        if(i >= chunks.length){ ctrl.close(); return; }
        ctrl.enqueue(enc.encode(chunks[i++]));
        setTimeout(step, opt.gap || 6);
      }
      setTimeout(step, 4);
    }
  });
  return new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } });
};
window.__uploadImage = function(){
  var c = document.createElement("canvas"); c.width = 64; c.height = 48;
  var g = c.getContext("2d"); g.fillStyle = "#7b6cf6"; g.fillRect(0, 0, 64, 48);
  return new Promise(function(res){
    c.toBlob(function(b){
      var file = new File([b], "test.png", { type: "image/png" });
      var dt = new DataTransfer(); dt.items.add(file);
      var inp = document.getElementById("fileInput");
      Object.defineProperty(inp, "files", { value: dt.files, configurable: true });
      inp.dispatchEvent(new Event("change", { bubbles: true }));
      res(true);
    }, "image/png");
  });
};
window.__wait = function(cond, ms){
  return new Promise(function(resolve, reject){
    var t0 = Date.now();
    (function poll(){
      var v = false; try{ v = cond(); }catch(e){}
      if(v) return resolve(v);
      if(Date.now() - t0 > (ms || 8000)) return reject(new Error("timeout: " + String(cond).slice(0, 140)));
      setTimeout(poll, 20);
    })();
  });
};
window.__results = [];
window.__check = function(name, ok, detail){ window.__results.push({ name: name, ok: !!ok, detail: detail === undefined ? "" : String(detail).slice(0, 300) }); };
window.__finish = function(){
  var d = document.createElement("div"); d.id = "TAG";
  d.textContent = JSON.stringify({ results: window.__results, jserr: window.__jserr });
  document.body.appendChild(d);
};
</script>
"""

SEED_RELAY = """try{ localStorage.clear(); localStorage.setItem("geoscope.ai.v1", JSON.stringify({base:"https://api.xpiki.com/v1",model:"claude-sonnet-4-6",key:"sk-test-relay",compare:"",proxy:true})); }catch(e){}"""
SEED_ANTH = """try{ localStorage.clear(); localStorage.setItem("geoscope.ai.v1", JSON.stringify({base:"https://api.anthropic.com/v1",model:"claude-sonnet-4-6",key:"sk-ant-test",compare:"",proxy:true})); }catch(e){}"""
SEED_BROKEN = """try{ localStorage.clear(); localStorage.setItem("geoscope.ai.v1", JSON.stringify({base:"https://api.anthropic.com/v1",model:"claude-sonnet-4-6",key:"sk-relay-not-ant",compare:"",proxy:true})); }catch(e){}"""

SCENARIOS = {}

SCENARIOS["stream_openai_direct"] = (SEED_RELAY, r"""
window.__sawStreaming = false;
new MutationObserver(function(){
  var o = document.getElementById("aiOut");
  if(o && o.classList.contains("streaming")) window.__sawStreaming = true;
}).observe(document.body, { subtree:true, attributes:true, attributeFilter:["class"], childList:true });

window.__mock = function(url, opts){
  if(url.indexOf("/chat/completions") >= 0){
    return Promise.resolve(window.__sse([
      'data: {"choices":[{"delta":{"role":"assistant"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"## Summary\\n"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"A **rural road** is visible.\\n\\n## Possible locations\\n"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"- Mandalay region\\n\\nCANDIDATES_JSON: [{\\"lat\\":21.9588,\\"lon\\":96.0891,\\"label\\":\\"Mandalay\\",\\"confidence\\":\\"medium\\"}]"}}]}\n\n',
      'data: [DONE]\n\n'
    ]));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};

(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.getElementById("aiStatus").textContent.indexOf("Done") >= 0; }, 12000);
    var out = document.getElementById("aiOut");
    var req = window.__log.filter(function(x){ return x.url.indexOf("/chat/completions") >= 0; });
    window.__check("one chat request", req.length === 1, req.length);
    window.__check("request asked for stream", req[0] && req[0].body.indexOf('"stream":true') >= 0);
    window.__check("streaming state observed", window.__sawStreaming);
    window.__check("report rendered from deltas", out.textContent.indexOf("rural road") >= 0 && out.innerHTML.indexOf("<strong>rural road</strong>") >= 0);
    window.__check("CANDIDATES_JSON stripped", out.textContent.indexOf("CANDIDATES_JSON") < 0);
    window.__check("candidate chip shown", document.querySelectorAll("#candRow .chip").length === 1 && document.getElementById("candRow").textContent.indexOf("Mandalay") >= 0);
    window.__check("status is doneMap", document.getElementById("aiStatus").textContent.indexOf("estimated location is open") >= 0, document.getElementById("aiStatus").textContent);
    window.__check("streaming class cleared", !out.classList.contains("streaming"));
    var hist = JSON.parse(localStorage.getItem("arrpay2.history.v1") || "[]");
    window.__check("history saved", hist.length === 1, hist.length);
    window.__check("nextSteps hidden when located", !document.getElementById("nextSteps").classList.contains("on"));
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["stream_anthropic_proxy"] = (SEED_ANTH, r"""
window.__sawStreaming = false;
new MutationObserver(function(){
  var o = document.getElementById("aiOut");
  if(o && o.classList.contains("streaming")) window.__sawStreaming = true;
}).observe(document.body, { subtree:true, attributes:true, attributeFilter:["class"], childList:true });

window.__mock = function(url, opts){
  if(url.indexOf("api.anthropic.com") >= 0) return Promise.reject(new TypeError("Failed to fetch"));
  if(url.indexOf("/api/proxy") >= 0){
    var up = (opts.headers && opts.headers["x-upstream-url"]) || "";
    var h64 = (opts.headers && opts.headers["x-upstream-headers"]) || "";
    var hdrs = {}; try{ hdrs = JSON.parse(atob(h64)); }catch(e){}
    window.__proxyInfo = { up: up, hdrs: hdrs, body: String(opts.body || "") };
    if(up.indexOf("/v1/messages") >= 0){
      return Promise.resolve(window.__sse([
        'event: message_start\ndata: {"type":"message_start","message":{"id":"m1"}}\n\n',
        'event: content_block_start\ndata: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n',
        'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"## Summary\\n"}}\n\n',
        'event: content_block_delta\ndata: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"This is **Yangon**.\\nCANDIDATES_JSON: [{\\"lat\\":16.8409,\\"lon\\":96.1735,\\"label\\":\\"Yangon\\",\\"confidence\\":\\"high\\"}]"}}\n\n',
        'event: message_stop\ndata: {"type":"message_stop"}\n\n'
      ]));
    }
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};

(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.getElementById("aiStatus").textContent.indexOf("Done") >= 0; }, 12000);
    var out = document.getElementById("aiOut");
    var pi = window.__proxyInfo || {};
    var body = {}; try{ body = JSON.parse(pi.body || "{}"); }catch(e){}
    window.__check("proxy upstream is /v1/messages", pi.up === "https://api.anthropic.com/v1/messages", pi.up);
    window.__check("proxy forwards x-api-key", pi.hdrs && pi.hdrs["x-api-key"] === "sk-ant-test");
    window.__check("proxy forwards anthropic-version", pi.hdrs && pi.hdrs["anthropic-version"] === "2023-06-01");
    window.__check("anthropic body has stream:true", body.stream === true);
    window.__check("anthropic body has top-level system", typeof body.system === "string" && body.system.length > 20);
    window.__check("direct call tried first", window.__log.length >= 2 && window.__log[0].url.indexOf("api.anthropic.com") >= 0 && window.__log[1].url.indexOf("/api/proxy") >= 0);
    window.__check("streaming state observed", window.__sawStreaming);
    window.__check("report rendered", out.textContent.indexOf("Yangon") >= 0 && out.innerHTML.indexOf("<strong>Yangon</strong>") >= 0);
    window.__check("candidate chip", document.querySelectorAll("#candRow .chip").length === 1);
    window.__check("status is doneMap", document.getElementById("aiStatus").textContent.indexOf("estimated location is open") >= 0, document.getElementById("aiStatus").textContent);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["stream_ignored_json"] = (SEED_RELAY, r"""
window.__mock = function(url, opts){
  if(url.indexOf("/chat/completions") >= 0){
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\n**Plain JSON** reply.\nCANDIDATES_JSON: []" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.getElementById("aiStatus").textContent.indexOf("No coordinates") >= 0; }, 10000);
    var out = document.getElementById("aiOut");
    var req = window.__log.filter(function(x){ return x.url.indexOf("/chat/completions") >= 0; });
    window.__check("stream:true was sent", req.length === 1 && req[0].body.indexOf('"stream":true') >= 0);
    window.__check("json reply rendered", out.textContent.indexOf("Plain JSON") >= 0 && out.innerHTML.indexOf("<strong>Plain JSON</strong>") >= 0);
    window.__check("no error class on status", document.getElementById("aiStatus").className !== "err", document.getElementById("aiStatus").className);
    window.__check("nextSteps shown", document.getElementById("nextSteps").classList.contains("on"));
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["stream_400_fallback"] = (SEED_RELAY, r"""
window.__mock = function(url, opts){
  if(url.indexOf("/chat/completions") >= 0){
    var body = {}; try{ body = JSON.parse(String(opts.body || "{}")); }catch(e){}
    if(body.stream === true) return Promise.resolve(window.__json({ error: { message: "stream not supported" } }, 400));
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nFallback worked.\nCANDIDATES_JSON: []" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.getElementById("aiStatus").textContent.indexOf("No coordinates") >= 0; }, 10000);
    var req = window.__log.filter(function(x){ return x.url.indexOf("/chat/completions") >= 0; });
    var b0 = {}, b1 = {};
    try{ b0 = JSON.parse(req[0].body); b1 = JSON.parse(req[1].body); }catch(e){}
    window.__check("two attempts", req.length === 2, req.length);
    window.__check("first attempt streamed", b0.stream === true);
    window.__check("second attempt non-stream", req[1] && b1.stream === undefined);
    window.__check("fallback report rendered", document.getElementById("aiOut").textContent.indexOf("Fallback worked") >= 0);
    window.__check("status not error", document.getElementById("aiStatus").className !== "err", document.getElementById("aiStatus").className);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["stream_partial_error"] = (SEED_RELAY, r"""
window.__mock = function(url, opts){
  if(url.indexOf("/chat/completions") >= 0){
    return Promise.resolve(window.__sse([
      'data: {"choices":[{"delta":{"content":"## Summary\\nPartial text before the drop"}}]}\n\n'
    ], { failAt: 1, failMsg: "socket closed by peer" }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ var s = document.getElementById("aiStatus"); return s.className === "err" && s.textContent.indexOf("Failed") >= 0; }, 10000);
    var out = document.getElementById("aiOut");
    window.__check("partial text kept", out.textContent.indexOf("Partial text before the drop") >= 0);
    window.__check("no retry after partial text", window.__log.filter(function(x){ return x.url.indexOf("/chat/completions") >= 0; }).length === 1, window.__log.length);
    window.__check("error mentions the cause", document.getElementById("aiStatus").textContent.indexOf("socket closed by peer") >= 0, document.getElementById("aiStatus").textContent);
    window.__check("streaming class cleared", !out.classList.contains("streaming"));
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["fetch_models_retry"] = (SEED_RELAY, r"""
var __n = 0;
window.__mock = function(url, opts){
  if(url.indexOf("/models") >= 0){
    __n++;
    if(__n === 1) return Promise.resolve(window.__json({ error: { message: "bad gateway" } }, 502));
    if(__n === 2) return Promise.resolve(window.__json({ error: { message: "slow down" } }, 429, { "Retry-After": "0" }));
    return Promise.resolve(window.__json({ data: [{ id: "claude-sonnet-4-6" }, { id: "claude-opus-4-8" }, { id: "claude-haiku-4-5" }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    document.getElementById("btnFetchModels").click();
    await window.__wait(function(){ return document.getElementById("apiTestOut").className.indexOf("ok") >= 0; }, 12000);
    var out = document.getElementById("apiTestOut"), sel = document.getElementById("aiModelSel");
    window.__check("three GET attempts", __n === 3 && window.__log.filter(function(x){ return x.url.indexOf("/models") >= 0 && x.method === "GET"; }).length === 3, __n);
    window.__check("ok message", out.textContent.indexOf("3 models found") >= 0, out.textContent);
    window.__check("options filled", sel.options.length === 3);
    window.__check("preferred model selected", sel.value === "claude-sonnet-4-6", sel.value);
    window.__check("select visible", sel.style.display === "inline-block");
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["no_coords_next_steps"] = (SEED_RELAY, r"""
window.__mainCalls = 0;
window.__mock = function(url, opts){
  if(url.indexOf("/chat/completions") >= 0){
    var body = {}; try{ body = JSON.parse(String(opts.body || "{}")); }catch(e){}
    var all = JSON.stringify(body.messages || []);
    if(all.indexOf("single video frame") >= 0){
      return Promise.resolve(window.__json({ choices: [{ message: { content: JSON.stringify({ summary: "road and trees", clues: ["road"], candidates: [{ lat: 21.9, lon: 96.1, label: "Mandalay", confidence: "medium" }] }) } }] }));
    }
    if(all.indexOf("analyzing individual frames") >= 0){
      return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nSynthesis says no coordinates.\nCANDIDATES_JSON: []" } }] }));
    }
    window.__mainCalls++;
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nUndetermined.\nCANDIDATES_JSON: []" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    var ns = document.getElementById("nextSteps");
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return ns.classList.contains("on") && document.getElementById("btnAnalyze").disabled === false; }, 10000);
    window.__check("nextSteps shown after no-coords", ns.classList.contains("on"));
    window.__check("status says no coordinates", document.getElementById("aiStatus").textContent.indexOf("No coordinates") >= 0, document.getElementById("aiStatus").textContent);
    window.__check("more-frames hidden for image", document.getElementById("btnNsMore").style.display === "none");
    window.__check("three action buttons present", document.getElementById("btnNsRetry") && document.getElementById("btnNsEach") && document.getElementById("btnNsMore"));

    document.getElementById("btnNsRetry").click();
    await window.__wait(function(){ return window.__mainCalls === 2 && document.getElementById("btnAnalyze").disabled === false && ns.classList.contains("on"); }, 10000);
    window.__check("retry re-ran analysis", window.__mainCalls === 2, window.__mainCalls);

    document.getElementById("btnNsEach").click();
    await window.__wait(function(){ return document.querySelectorAll("#frameTable tbody tr").length >= 1 && document.querySelector("#frameTable .ft-cand") && document.getElementById("btnSynth").disabled === false; }, 12000);
    window.__check("per-frame ran from nextSteps", document.querySelectorAll("#frameTable tbody tr").length === 1);
    window.__check("nextSteps hidden during per-frame", !ns.classList.contains("on"));

    document.getElementById("btnSynth").click();
    await window.__wait(function(){ return document.getElementById("aiOut").textContent.indexOf("Synthesis says no coordinates") >= 0 && document.getElementById("btnSynth").disabled === false; }, 12000);
    window.__check("synthesis rendered", document.getElementById("aiOut").textContent.indexOf("Synthesis says no coordinates") >= 0);
    window.__check("nextSteps shown again after empty synthesis", ns.classList.contains("on"));
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["burmese_next_steps"] = (SEED_RELAY, r"""
window.__mock = function(url, opts){
  if(url.indexOf("/chat/completions") >= 0){
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nUndetermined.\nCANDIDATES_JSON: []" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    document.querySelector('.lang-switch button[data-lang="my"]').click();
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.getElementById("nextSteps").classList.contains("on") && document.getElementById("btnAnalyze").disabled === false; }, 10000);
    window.__check("burmese nextSteps title", document.querySelector("#nextSteps .ns-title").textContent === "ကိုဩဒိနိတ် မရသေးပါ — အောက်ပါတို့ကို စမ်းကြည့်ပါ:", document.querySelector("#nextSteps .ns-title").textContent);
    window.__check("burmese retry label", document.getElementById("btnNsRetry").textContent === "ထပ်မေးမည်", document.getElementById("btnNsRetry").textContent);
    window.__check("burmese each label", document.getElementById("btnNsEach").textContent === "ဖရိမ်တစ်ခုချင်း စစ်မည်", document.getElementById("btnNsEach").textContent);
    window.__check("burmese status", document.getElementById("aiStatus").textContent.indexOf("ကိုဩဒိနိတ်") >= 0, document.getElementById("aiStatus").textContent);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["heal_relay_regression"] = (SEED_BROKEN, r"""
window.__mock = function(url, opts){
  if(url.indexOf("api.xpiki.com") >= 0) return Promise.reject(new TypeError("Failed to fetch"));
  if(url.indexOf("/api/proxy") >= 0){
    var up = (opts.headers && opts.headers["x-upstream-url"]) || "";
    if(up.indexOf("api.xpiki.com") >= 0 && up.indexOf("/chat/completions") >= 0){
      return Promise.resolve(window.__json({ choices: [{ message: { content: "OK" } }] }));
    }
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    window.__check("base healed on load", document.getElementById("aiBase").value === "https://api.xpiki.com/v1", document.getElementById("aiBase").value);
    window.__check("heal note shown", document.getElementById("apiTestOut").textContent.indexOf("↪") >= 0, document.getElementById("apiTestOut").textContent);
    document.getElementById("btnTestApi").click();
    await window.__wait(function(){ return document.getElementById("apiTestOut").className.indexOf("ok") >= 0; }, 10000);
    var txt = document.getElementById("apiTestOut").textContent;
    window.__check("test connection ok via proxy", txt.indexOf("Connected") >= 0 && txt.indexOf("OK") >= 0, txt);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")


SCENARIOS["map_high_zoom_layout"] = (SEED_RELAY, r"""
function __tiles(){
  return Array.prototype.slice.call(document.querySelectorAll("#mapWorld img.tile"));
}
function __stats(){
  var mv = document.getElementById("mapView").getBoundingClientRect();
  var ts = __tiles(), maxAbs = 0, lefts = {}, minL = 1e9, maxL = -1e9, inView = 0;
  ts.forEach(function(t){
    var l = parseFloat(t.style.left), tp = parseFloat(t.style.top);
    if(!isFinite(l) || !isFinite(tp)){ maxAbs = Infinity; return; }
    maxAbs = Math.max(maxAbs, Math.abs(l), Math.abs(tp));
    var r = t.getBoundingClientRect();
    lefts[Math.round(r.left)] = 1;
    minL = Math.min(minL, r.left); maxL = Math.max(maxL, r.left);
    if(r.right > mv.left && r.left < mv.right && r.bottom > mv.top && r.top < mv.bottom) inView++;
  });
  return { n: ts.length, maxAbs: maxAbs, distinctLeft: Object.keys(lefts).length, spread: maxL - minL, inView: inView, mv: mv };
}
(async function(){
  try{
    window.prompt = function(){ return "PinTest"; };
    await window.__uploadImage();
    await window.__wait(function(){ return document.getElementById("verifyPanel").classList.contains("on") && __tiles().length > 0; }, 10000);
    var mv = document.getElementById("mapView");
    var z0 = __stats();
    window.__check("initial tiles rendered", z0.n > 0 && z0.inView > 0, z0.n + " tiles, " + z0.inView + " in view");
    window.__check("initial tiles bounded", z0.maxAbs < 4000, z0.maxAbs);
    window.__check("world centred via transform", /^translate\(\s*324/.test(document.getElementById("mapWorld").style.transform) || document.getElementById("mapWorld").style.transform.indexOf((mv.clientWidth/2) + "px") >= 0, document.getElementById("mapWorld").style.transform);

    for(var i = 0; i < 13; i++) document.getElementById("zoomIn").click();
    var z1 = __stats();
    window.__check("zoom 19 keeps tile count", z1.n > 0, z1.n);
    window.__check("zoom 19 tile offsets are view-relative", z1.maxAbs < 4000, z1.maxAbs);
    window.__check("zoom 19 tiles spread across the view", z1.distinctLeft >= 3 && z1.spread > 256, z1.distinctLeft + " cols / spread " + Math.round(z1.spread));
    window.__check("zoom 19 tiles visible in map rect", z1.inView >= 4, z1.inView);

    // pin at centre must sit near the view centre, not at a clamped coordinate
    document.getElementById("btnPin").click();
    var pw = document.querySelector("#pinLayer .pin-wrap");
    var pinOk = false, pinLeft = 0;
    if(pw){
      var pr = pw.getBoundingClientRect(), mr = mv.getBoundingClientRect();
      pinLeft = parseFloat(pw.style.left);
      pinOk = Math.abs((pr.left) - (mr.left + mr.width/2)) < 4 && Math.abs(pinLeft) < 4000;
    }
    window.__check("pin positioned view-relative at centre", pinOk, "left=" + pinLeft);

    // drag 120px right -> map pans, then re-centres on pointerup
    var mr = mv.getBoundingClientRect();
    var cx0 = mr.left + mr.width/2, cy0 = mr.top + mr.height/2;
    var before = document.getElementById("centerCoord").textContent;
    function pe(type, x, y){
      mv.dispatchEvent(new PointerEvent(type, { bubbles:true, cancelable:true, clientX:x, clientY:y, pointerId:1, isPrimary:true }));
    }
    pe("pointerdown", cx0, cy0);
    pe("pointermove", cx0 + 60, cy0 + 10);
    pe("pointermove", cx0 + 120, cy0 + 20);
    var dragTr = document.getElementById("mapWorld").style.transform;
    window.__check("drag moves world by pointer delta", dragTr.indexOf("px") > 0 && dragTr !== ("translate(" + (mv.clientWidth/2) + "px, " + (mv.clientHeight/2) + "px)") && dragTr !== ("translate(" + (mv.clientWidth/2) + "px," + (mv.clientHeight/2) + "px)"), dragTr);
    pe("pointerup", cx0 + 120, cy0 + 20);
    var after = document.getElementById("centerCoord").textContent;
    window.__check("drag changes centre coordinates", before !== after, before + " -> " + after);
    var z2 = __stats();
    window.__check("after drag tiles still bounded", z2.maxAbs < 4000 && z2.inView >= 4, z2.maxAbs + " / " + z2.inView);
    window.__check("after drag world re-centred", Math.abs(parseFloat(document.getElementById("mapWorld").style.transform.replace(/[^0-9.\-]/g, " ").trim().split(/\s+/)[0]) - mv.clientWidth/2) < 1, document.getElementById("mapWorld").style.transform);

    await new Promise(function(r){ setTimeout(r, 2500); });
    var z3 = __stats();
    window.__check("after native-zoom probe tiles still bounded", z3.maxAbs < 4000 && z3.inView >= 4, z3.maxAbs + " / " + z3.inView);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["map_zoom_precision"] = (SEED_RELAY, r"""
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ return document.getElementById("verifyPanel").classList.contains("on") && document.querySelectorAll("#mapWorld img.tile").length > 0; }, 10000);
    var cc = document.getElementById("centerCoord"), dms = document.getElementById("centerDms"), badge = document.getElementById("mapZoomLvl");
    window.__check("centre readout has 6 decimals", /^\d+\.\d{6}, \d+\.\d{6}$/.test(cc.textContent.trim()), cc.textContent);
    window.__check("DMS readout shown", /°.*′.*″[NS]/.test(dms.textContent) && /°.*′.*″[EW]/.test(dms.textContent), dms.textContent);
    window.__check("zoom badge starts at Zoom 6", badge.textContent.trim() === "Zoom 6", badge.textContent);
    var mv = document.getElementById("mapView");
    mv.focus();
    mv.dispatchEvent(new KeyboardEvent("keydown", { key:"+", bubbles:true, cancelable:true }));
    window.__check("keyboard + zooms in", badge.textContent.trim() === "Zoom 7", badge.textContent);
    var before = cc.textContent;
    mv.dispatchEvent(new KeyboardEvent("keydown", { key:"ArrowRight", bubbles:true, cancelable:true }));
    window.__check("keyboard ArrowRight pans", cc.textContent !== before, before + " -> " + cc.textContent);
    var r = mv.getBoundingClientRect();
    mv.dispatchEvent(new MouseEvent("dblclick", { bubbles:true, cancelable:true, clientX: r.left + r.width/2, clientY: r.top + r.height/2 }));
    window.__check("double-click zooms in", badge.textContent.trim() === "Zoom 8", badge.textContent);
    mv.dispatchEvent(new MouseEvent("dblclick", { bubbles:true, cancelable:true, shiftKey:true, clientX: r.left + r.width/2, clientY: r.top + r.height/2 }));
    window.__check("shift double-click zooms out", badge.textContent.trim() === "Zoom 7", badge.textContent);

    for(var i = 0; i < 12; i++) document.getElementById("zoomIn").click();
    await window.__wait(function(){ return badge.textContent.indexOf("×2") >= 0; }, 9000);
    window.__check("overzoom badge at zoom 19 shows x2", badge.textContent.trim() === "Zoom 19 · ×2", badge.textContent);
    var credit = document.getElementById("mapCredit").textContent;
    window.__check("credit notes upscaled tiles", credit.indexOf("upscaled ×2") >= 0, credit);
    var tiles = Array.prototype.slice.call(document.querySelectorAll("#mapWorld img.tile"));
    var sized = tiles.filter(function(t){ return t.style.width === "512px"; }).length;
    window.__check("tiles rendered at 512px (2x)", sized > 0, sized + "/" + tiles.length);
    document.getElementById("zoomIn").click();
    await window.__wait(function(){ return badge.textContent.indexOf("×4") >= 0; }, 9000);
    window.__check("zoom 20 caps at x4 (native+2)", badge.textContent.trim() === "Zoom 20 · ×4", badge.textContent);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["field_check_pipeline"] = (SEED_RELAY, r"""
window.__geoLog = [];
window.__fcReq = null;
window.__mock = function(url, opts){
  if(url.indexOf("/api/geo?") >= 0){
    window.__geoLog.push(url);
    var type = (url.match(/[?&]type=([a-z]+)/) || [])[1];
    if(type === "reverse"){
      return Promise.resolve(window.__json({ displayName: "Inwa, Mandalay, Mandalay Region, Myanmar", name: "", category: "place", type: "village", address: { village: "Inwa", town: "", city: "Mandalay", county: "", state: "Mandalay Region", country: "Myanmar", country_code: "mm" } }));
    }
    if(type === "wiki"){
      return Promise.resolve(window.__json({ items: [{ title: "Inwa", lang: "en", distM: 1200, extract: "Inwa is an ancient city in Mandalay Region.", url: "https://en.wikipedia.org/wiki/Inwa" }] }));
    }
    if(type === "poi"){
      return Promise.resolve(window.__json({ items: [{ name: "Shwe Kyaung", nameEn: "Bagaya Monastery", category: "tourism", distM: 800, lat: 22.034, lon: 96.472 }] }));
    }
    return Promise.resolve(window.__json({ items: [] }));
  }
  if(url.indexOf("/chat/completions") >= 0){
    var body = {}; try{ body = JSON.parse(String(opts.body || "{}")); }catch(e){}
    var sys = (body.messages && body.messages[0] && body.messages[0].content) || "";
    if(String(sys).indexOf("FIELD CHECK") >= 0){
      window.__fcReq = body;
      var txt = "## Field check\nLooks like the same field pattern.\n\nFIELD_JSON: {\"consistent\":\"yes\",\"matchScore\":82,\"evidence\":[\"field rows match\",\"red roofs to the north\"],\"mismatches\":[\"no large tree visible\"],\"refined\":{\"lat\":22.0345,\"lon\":96.4725,\"label\":\"Inwa farm\"},\"confidence\":\"medium\",\"summary\":\"Consistent with the frames.\"}";
      return Promise.resolve(window.__json({ choices: [{ message: { content: txt } }] }));
    }
    if(String(sys).indexOf("DETAIL_JSON") >= 0){
      window.__dtReq = body;
      var dt = "## Signs\n- one banner\n\nDETAIL_JSON: {\"readable\":true,\"signs\":[{\"text\":\"မင်္ဂလာ\",\"where\":\"banner top-left\",\"script\":\"Burmese\",\"confidence\":\"medium\"}],\"plates\":[{\"text\":\"7K-1234\",\"where\":\"truck\",\"confidence\":\"low\"}],\"landmarks\":[\"teak monastery wall\"],\"clothing\":[\"longyi\"],\"otherClues\":[\"flower baskets\"],\"note\":\"fine\"}";
      return Promise.resolve(window.__json({ choices: [{ message: { content: dt } }] }));
    }
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nFlower field.\nCANDIDATES_JSON: [{\"lat\":22.034,\"lon\":96.472,\"label\":\"Inwa farm\",\"confidence\":\"medium\"}]" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.querySelectorAll("#candRow .chip").length === 1; }, 12000);
    window.__check("candidate chip shows 6 decimals", document.querySelector("#candRow .chip").textContent.indexOf("22.034000, 96.472000") >= 0, document.querySelector("#candRow .chip").textContent);
    document.getElementById("btnFieldCheck").click();
    await window.__wait(function(){ return document.querySelectorAll("#fieldOut .fc-card").length === 1 && document.getElementById("btnFieldCheck").disabled === false; }, 20000);
    var geo = window.__geoLog.join(" | ");
    window.__check("reverse geocode requested", geo.indexOf("type=reverse") >= 0 && geo.indexOf("lat=22.034000") >= 0 && geo.indexOf("lon=96.472000") >= 0, geo);
    window.__check("wiki + poi requested", geo.indexOf("type=wiki") >= 0 && geo.indexOf("type=poi") >= 0, geo);
    var req = window.__fcReq || {};
    var user = (req.messages && req.messages[1] && req.messages[1].content) || [];
    var txt = (user[0] && user[0].text) || "";
    var imgs = user.filter(function(x){ return x.type === "image_url"; });
    window.__check("field request lists candidate", txt.indexOf("CANDIDATE 1: \"Inwa farm\" at 22.034000, 96.472000") >= 0, txt.slice(0, 160));
    window.__check("field request has map database facts", txt.indexOf("Inwa, Mandalay, Mandalay Region, Myanmar") >= 0 && txt.indexOf("NEARBY WIKIPEDIA ARTICLES") >= 0 && txt.indexOf("Inwa is an ancient city") >= 0, txt.slice(0, 400));
    window.__check("field request has nearby OSM features", txt.indexOf("NEARBY NAMED OPENSTREETMAP FEATURES") >= 0 && txt.indexOf("Shwe Kyaung") >= 0 && txt.indexOf("800 m") >= 0);
    window.__check("field request has satellite context + detail", txt.indexOf("Satellite CONTEXT image") >= 0 && txt.indexOf("Satellite DETAIL image") >= 0 && txt.indexOf("m/px") >= 0);
    window.__check("field request carries satellite images + frame", imgs.length >= 3, imgs.length);
    window.__check("field system prompt asks for FIELD_JSON", String(req.messages[0].content).indexOf("FIELD_JSON") >= 0);
    var card = document.querySelector("#fieldOut .fc-card");
    window.__check("verdict card shown", card && card.querySelector(".fc-verdict").textContent.indexOf("Consistent") >= 0 && card.querySelector(".fc-verdict").textContent.indexOf("82/100") >= 0, card && card.querySelector(".fc-verdict").textContent);
    var facts = card.textContent;
    window.__check("card lists place, wiki, poi", facts.indexOf("Inwa, Mandalay, Mandalay Region, Myanmar") >= 0 && facts.indexOf("Inwa (1200 m)") >= 0 && facts.indexOf("Shwe Kyaung (800 m)") >= 0, facts.slice(0, 300));
    window.__check("card lists evidence and mismatch", card.querySelectorAll(".fc-ev:not(.bad) li").length === 2 && card.querySelectorAll(".fc-ev.bad li").length === 1);
    window.__check("card has no raw FIELD_JSON", card.textContent.indexOf("FIELD_JSON") < 0);
    var apply = card.querySelector(".fc-apply");
    window.__check("refined spot button shown", !!apply && apply.textContent.indexOf("22.034500, 96.472500") >= 0, apply && apply.textContent);
    apply.click();
    await window.__wait(function(){ return document.querySelectorAll("#candRow .chip").length === 2; }, 4000);
    window.__check("refined candidate added", document.querySelectorAll("#candRow .chip").length === 2 && document.getElementById("candRow").textContent.indexOf("22.034500, 96.472500") >= 0, document.getElementById("candRow").textContent);
    window.__check("map flew to refined spot", document.getElementById("centerCoord").textContent.indexOf("22.0345") >= 0, document.getElementById("centerCoord").textContent);
    window.__check("field status done", document.getElementById("fieldStatus").textContent.indexOf("finished") >= 0, document.getElementById("fieldStatus").textContent);

    // detail pass on the same frame
    document.getElementById("btnDetailPass").click();
    await window.__wait(function(){ return document.querySelectorAll("#detailOut .fc-card").length === 1 && document.getElementById("btnDetailPass").disabled === false; }, 15000);
    var dreq = window.__dtReq || {};
    var duser = (dreq.messages && dreq.messages[1] && dreq.messages[1].content) || [];
    var dimgs = duser.filter(function(x){ return x.type === "image_url"; });
    window.__check("detail request sends 4 crops", dimgs.length === 4, dimgs.length);
    window.__check("detail request describes quadrants", String(duser[0].text).indexOf("2× enlarged, sharpened overlapping quadrants") >= 0);
    var dcard = document.querySelector("#detailOut .fc-card");
    window.__check("detail card shows sign text", dcard.querySelector(".dt-quote").textContent === "မင်္ဂလာ", dcard.querySelector(".dt-quote").textContent);
    window.__check("detail card shows script + landmarks", dcard.textContent.indexOf("Burmese") >= 0 && dcard.textContent.indexOf("teak monastery wall") >= 0 && dcard.textContent.indexOf("flower baskets") >= 0);
    window.__check("detail status done", document.getElementById("detailStatus").textContent.indexOf("finished") >= 0, document.getElementById("detailStatus").textContent);

    document.getElementById("btnFieldClear").click();
    window.__check("field clear hides panel", !document.getElementById("fieldWrap").classList.contains("on") && document.querySelectorAll("#fieldOut .fc-card").length === 0);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["xmp_gps_metadata"] = (SEED_RELAY, r"""
(async function(){
  try{
    // Build a real JPEG (canvas) and splice an XMP APP1 segment right after SOI.
    var c = document.createElement("canvas"); c.width = 64; c.height = 48;
    var g = c.getContext("2d"); g.fillStyle = "#224466"; g.fillRect(0, 0, 64, 48);
    var jpegBlob = await new Promise(function(res){ c.toBlob(res, "image/jpeg", 0.8); });
    var jb = new Uint8Array(await jpegBlob.arrayBuffer());
    var xmp = '<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?><x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description xmlns:exif="http://ns.adobe.com/exif/1.0/" exif:GPSLatitude="22,2.04N" exif:GPSLongitude="96,28.32E" exif:DateTimeOriginal="2026:12:22 14:05:09"/></rdf:RDF></x:xmpmeta><?xpacket end="w"?>';
    var hdr = "http://ns.adobe.com/xap/1.0/\u0000";
    var segLen = hdr.length + xmp.length + 2;
    var seg = new Uint8Array(2 + segLen);
    seg[0] = 0xFF; seg[1] = 0xE1; seg[2] = (segLen >> 8) & 255; seg[3] = segLen & 255;
    for(var i = 0; i < hdr.length; i++) seg[4 + i] = hdr.charCodeAt(i);
    for(var k = 0; k < xmp.length; k++) seg[4 + hdr.length + k] = xmp.charCodeAt(k) & 255;
    var out = new Uint8Array(jb.length + seg.length);
    out.set(jb.subarray(0, 2), 0);
    out.set(seg, 2);
    out.set(jb.subarray(2), 2 + seg.length);
    var file = new File([out], "xmp-test.jpg", { type: "image/jpeg" });
    var dt = new DataTransfer(); dt.items.add(file);
    var inp = document.getElementById("fileInput");
    Object.defineProperty(inp, "files", { value: dt.files, configurable: true });
    inp.dispatchEvent(new Event("change", { bubbles: true }));
    await window.__wait(function(){ return document.getElementById("metaList").textContent.indexOf("XMP") >= 0; }, 8000);
    var meta = document.getElementById("metaList").textContent;
    window.__check("XMP GPS parsed", meta.indexOf("22.034000, 96.471000") >= 0 || meta.indexOf("22.034000, 96.472000") >= 0, meta.slice(0, 400));
    window.__check("GPS source marked XMP", meta.indexOf("(XMP)") >= 0, meta.slice(0, 400));
    window.__check("XMP date parsed", meta.indexOf("2026-12-22 14:05:09") >= 0, meta.slice(0, 500));
    await window.__wait(function(){ return document.getElementById("centerCoord").textContent.indexOf("22.034") >= 0; }, 4000);
    window.__check("map jumped to XMP GPS", document.getElementById("centerCoord").textContent.indexOf("22.034") >= 0, document.getElementById("centerCoord").textContent);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["map_wheel_ghost_caps"] = (SEED_RELAY, r"""
function __tileInfo(){
  var ts = Array.prototype.slice.call(document.querySelectorAll("#mapWorld img.tile"));
  var loaded = ts.filter(function(t){ return t.complete && t.naturalWidth > 0; });
  var bad = ts.filter(function(t){ var u = t.getAttribute("src") || ""; return /\/tile\/(20|21)\//.test(u); });
  return {
    n: ts.length, loaded: loaded.length, badZoom: bad.length,
    badge: document.getElementById("mapZoomLvl").textContent.trim(),
    credit: document.getElementById("mapCredit").textContent,
    cur: document.querySelectorAll("#mapCur img.tile").length,
    prev: document.querySelectorAll("#mapPrev img.tile").length,
    loadOn: document.getElementById("mapLoad").classList.contains("on"),
    loadTxt: document.getElementById("mapLoad").textContent
  };
}
function __sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ return document.getElementById("verifyPanel").classList.contains("on") && document.querySelectorAll("#mapWorld img.tile").length > 0; }, 10000);
    document.getElementById("coordInput").value = "22.035000, 96.460000";
    document.getElementById("btnGo").click();
    await window.__wait(function(){ return document.getElementById("mapZoomLvl").textContent.indexOf("Zoom 14") >= 0 && document.querySelectorAll("#mapCur img.tile").length > 0; }, 12000);
    await __sleep(1200);
    var mv = document.getElementById("mapView");
    var r = mv.getBoundingClientRect();
    var cx = r.left + r.width/2, cy = r.top + r.height/2;
    function wheel(dy){ mv.dispatchEvent(new WheelEvent("wheel", { bubbles:true, cancelable:true, clientX:cx, clientY:cy, deltaY:dy, deltaMode:0 })); }
    // 1) trackpad swipe: 30 tiny events = -240px total -> 2 zoom steps (not 30)
    for(var i = 0; i < 30; i++){ wheel(-8); await __sleep(12); }
    var a = __tileInfo();
    window.__check("30 tiny wheel events = 2 zoom steps", a.badge === "Zoom 16", a.badge);
    await __sleep(1500);
    // 2) single mouse notch steps exactly one level, and a scaled ghost of the
    //    previous zoom stays visible while the new level loads
    wheel(-100);
    var b = __tileInfo();
    window.__check("one mouse notch = +1 zoom", b.badge === "Zoom 17", b.badge);
    window.__check("ghost layer holds old tiles during zoom", b.prev > 0 && b.cur > 0, "prev=" + b.prev + " cur=" + b.cur);
    window.__check("loading chip visible while tiles load", b.loadOn && b.loadTxt.indexOf("Loading imagery") >= 0, b.loadTxt);
    await __sleep(1800);
    var c = __tileInfo();
    window.__check("ghost layer removed after new tiles arrive", c.prev === 0 && c.loaded >= 4, "prev=" + c.prev + " loaded=" + c.loaded);
    window.__check("loading chip hidden when settled", !c.loadOn, c.loadTxt);
    // 3) storm up to the cap: never requests z20/z21 tiles, overzoom badge shows
    for(var j = 0; j < 30; j++){ wheel(-100); await __sleep(8); }
    await __wait(function(){ return document.getElementById("mapZoomLvl").textContent.indexOf("×4") >= 0; }, 9000);
    await __sleep(1200);
    var d = __tileInfo();
    window.__check("zoom capped at 20 with x4 overzoom", d.badge === "Zoom 20 · ×4", d.badge);
    window.__check("never requests tiles above z19", d.badZoom === 0 && d.n > 0, "bad=" + d.badZoom + " tiles=" + d.n);
    window.__check("credit notes upscale", d.credit.indexOf("upscaled ×4") >= 0, d.credit);
    window.__check("overzoom tiles loaded", d.loaded >= 4 && d.prev === 0, "loaded=" + d.loaded + " prev=" + d.prev);
    // 4) labels load after base tiles (debounced)
    await __sleep(900);
    var e = __tileInfo();
    window.__check("label tiles follow base tiles", document.querySelectorAll("#mapCur img.tile.labels").length > 0, e.n);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["astra_verification"] = (SEED_RELAY, r"""
// Fabricate tile images for Wayback / Esri tile hosts so this scenario never depends on the network.
(function(){
  var RealImage = window.Image;
  var fakeData = null;
  try{
    var c = document.createElement("canvas"); c.width = 256; c.height = 256;
    var g = c.getContext("2d");
    g.fillStyle = "#5b6b4a"; g.fillRect(0, 0, 256, 256);
    g.fillStyle = "#b99a6b"; g.fillRect(60, 50, 90, 70);
    g.fillStyle = "#8a6a4a"; g.fillRect(160, 140, 60, 50);
    fakeData = c.toDataURL("image/jpeg", 0.7);
  }catch(e){}
  function FakeImage(){
    var im = new RealImage();
    var realSrc = "";
    try{
      Object.defineProperty(im, "src", {
        configurable: true,
        get: function(){ return realSrc; },
        set: function(v){
          realSrc = String(v);
          var fake = fakeData && /wayback\.maptiles\.arcgis\.com|arcgisonline\.com|gibs\.earthdata\.nasa\.gov/.test(realSrc);
          var d = Object.getOwnPropertyDescriptor(RealImage.prototype, "src");
          d.set.call(im, fake ? fakeData : realSrc);
        }
      });
    }catch(e){}
    return im;
  }
  FakeImage.prototype = RealImage.prototype;
  window.Image = FakeImage;
})();
window.__fcReq = null; window.__vdReq = null;
window.__wbCalls = { meta: 0, elev: 0, cfg: 0 };
var WB_RELS = [
  ["101", "World Imagery (Wayback 2016-03-01)", "20160301", 0.5],
  ["202", "World Imagery (Wayback 2019-03-01)", "20190301", 0.5],
  ["303", "World Imagery (Wayback 2022-03-01)", "20220118", 0.5],
  ["404", "World Imagery (Wayback 2026-03-01)", "20260123", 0.34]
];
window.__mock = function(url, opts){
  url = String(url);
  if(url.indexOf("waybackconfig.json") >= 0){
    window.__wbCalls.cfg++;
    var cfg = {};
    WB_RELS.forEach(function(r){
      cfg[r[0]] = { itemTitle: r[1], itemURL: "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/" + r[0] + "/{level}/{row}/{col}", metadataLayerUrl: "https://metadata.test/World_Imagery_Metadata_" + r[0] + "/MapServer" };
    });
    return Promise.resolve(window.__json(cfg));
  }
  if(url.indexOf("metadata.test/") >= 0){
    window.__wbCalls.meta++;
    var rel = (url.match(/Metadata_(\d+)/) || [])[1];
    var row = WB_RELS.filter(function(r){ return r[0] === rel; })[0];
    var feats = row ? [{ attributes: { SRC_DATE: Number(row[2]), NICE_NAME: "Vivid", SRC_RES: row[3] } }] : [];
    return Promise.resolve(window.__json({ features: feats }));
  }
  if(url.indexOf("api.open-meteo.com/v1/elevation") >= 0){
    window.__wbCalls.elev++;
    var m = url.match(/latitude=([^&]+)/);
    var n = m ? m[1].split(",").length : 0;
    var el = [];
    for(var i = 0; i < n; i++) el.push(i < 50 ? 200 : (i <= 70 ? 200 + (i - 50) * 20 : Math.max(200, 600 - (i - 70) * 20)));
    return Promise.resolve(window.__json({ elevation: el }));
  }
  if(url.indexOf("/api/geo?") >= 0){
    var type = (url.match(/[?&]type=([a-z]+)/) || [])[1];
    if(type === "reverse") return Promise.resolve(window.__json({ displayName: "Hlwe Seik, Kanbalu, Sagaing Region, Myanmar", name: "", category: "place", type: "village", address: { village: "Hlwe Seik", town: "", city: "", county: "Kanbalu", state: "Sagaing Region", country: "Myanmar", country_code: "mm" } }));
    if(type === "wiki") return Promise.resolve(window.__json({ items: [] }));
    if(type === "poi") return Promise.resolve(window.__json({ items: [{ name: "Hlwe Seik", nameEn: "", category: "place", distM: 120, lat: 23.21762, lon: 95.78187 }] }));
    return Promise.resolve(window.__json({ items: [] }));
  }
  if(url.indexOf("gibs.earthdata.nasa.gov") >= 0){
    window.__hlsCalls = (window.__hlsCalls || 0) + 1;
    return Promise.resolve(new Response("<Domains><DimensionDomain><ows:Identifier>time</ows:Identifier><Domain>2026-11-01/2026-12-19/P1D</Domain></DimensionDomain></Domains>", { status: 200, headers: { "Content-Type": "application/xml" } }));
  }
  if(url.indexOf("/chat/completions") >= 0){
    var body = {}; try{ body = JSON.parse(String(opts.body || "{}")); }catch(e){}
    var sys = String((body.messages && body.messages[0] && body.messages[0].content) || "");
    if(sys.indexOf("FINAL LOCATION VERDICT") >= 0){
      window.__vdReq = body;
      var vt = "## Verdict\nThe road segment in the south-west of the village is the best match.\n\nVERDICT_JSON: {\"lat\":23.21754,\"lon\":95.78172,\"label\":\"Hlwe Seik · Shwebo–Myitkyina Road\",\"precisionM\":25,\"confidence\":\"medium\",\"whyBest\":[\"same three-roof cluster north of the track\",\"ridgeline matches the horizon profile\",\"track visible on 2022 and 2026 imagery\"],\"checks\":[{\"name\":\"field check\",\"status\":\"pass\",\"note\":\"field rows and roofs match\"},{\"name\":\"imagery over time\",\"status\":\"pass\",\"note\":\"roofs B and C present on all dates\"},{\"name\":\"terrain horizon\",\"status\":\"partial\",\"note\":\"ridge height close\"},{\"name\":\"caption/speech clues\",\"status\":\"fail\",\"note\":\"caption gives no place name\"}],\"limits\":[\"estimated area, not a confidence interval\",\"filming date unverified\"],\"nextSteps\":[\"check the bend at 7.4 km on 2024 imagery\"],\"summary\":\"Road segment south-west of Hlwe Seik, roughly 70 m south-west of track E.\"}";
      return Promise.resolve(window.__json({ choices: [{ message: { content: vt } }] }));
    }
    if(sys.indexOf("FIELD CHECK") >= 0){
      window.__fcReq = body;
      var ft = "## Field check\nConsistent.\n\nFIELD_JSON: {\"consistent\":\"yes\",\"matchScore\":84,\"evidence\":[\"roof cluster matches 2022-01-18 imagery\",\"ridgeline fits the horizon profile\"],\"mismatches\":[\"one roof missing in 2016\"],\"refined\":null,\"confidence\":\"medium\",\"summary\":\"Consistent with the frames.\"}";
      return Promise.resolve(window.__json({ choices: [{ message: { content: ft } }] }));
    }
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nRoadside village.\nCANDIDATES_JSON: [{\"lat\":23.21762,\"lon\":95.78187,\"label\":\"Hlwe Seik\",\"confidence\":\"medium\"}]" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
function __sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.querySelectorAll("#candRow .chip").length === 1; }, 12000);
    var cl = document.getElementById("clues");
    cl.value = "Caption: PDF drone clip near Kanbalu. Speech: Burmese, engine noise.";
    cl.dispatchEvent(new Event("input", { bubbles: true }));
    // imagery over time
    document.getElementById("btnImageryTime").click();
    await window.__wait(function(){ return document.querySelectorAll("#timeOut img.it-img").length === 1 && document.getElementById("btnImageryTime").disabled === false; }, 15000);
    var tst = document.getElementById("timeStatus").textContent;
    var shots = Array.prototype.slice.call(document.querySelectorAll("#timeOut .it-shot")).map(function(x){ return x.textContent; });
    window.__check("imagery over time loads 4 dated panels", document.querySelectorAll("#timeOut .it-shot").length === 4 && tst.indexOf("2016-03-01") >= 0 && tst.indexOf("2026-01-23") >= 0, tst + " | " + shots.join(" / "));
    window.__check("imagery strip image rendered", /^data:image\/jpeg/.test(document.querySelector("#timeOut img.it-img").getAttribute("src")), (document.querySelector("#timeOut img.it-img").getAttribute("src") || "").slice(0, 30));
    window.__check("wayback metadata queried", window.__wbCalls.meta >= 1 && window.__wbCalls.cfg === 1, JSON.stringify(window.__wbCalls));
    // terrain horizon
    document.getElementById("tnBearing").value = "120";
    document.getElementById("tnDist").value = "15";
    document.getElementById("tnEye").value = "2";
    document.getElementById("btnTerrainRun").click();
    await window.__wait(function(){ return document.querySelectorAll("#terrainOut img.it-img").length === 1 && document.getElementById("btnTerrainRun").disabled === false; }, 12000);
    var tt = document.getElementById("terrainStatus").textContent;
    var tstats = document.getElementById("terrainOut").textContent;
    window.__check("terrain horizon computes skyline", tt.indexOf("2.73") >= 0 && tt.indexOf("8.34 km") >= 0 && tt.indexOf("200 m") >= 0, tt);
    window.__check("terrain stats + profile image shown", /^data:image\/jpeg/.test(document.querySelector("#terrainOut img.it-img").getAttribute("src")) && tstats.indexOf("120°") >= 0, tstats.slice(0, 160));
    window.__check("open-meteo elevation sampled 100 points", window.__wbCalls.elev >= 1, JSON.stringify(window.__wbCalls));
    // field check carries imagery over time + terrain + clues
    document.getElementById("btnFieldCheck").click();
    await window.__wait(function(){ return document.querySelectorAll("#fieldOut .fc-card").length === 1 && document.getElementById("btnFieldCheck").disabled === false; }, 25000);
    var freq = window.__fcReq || {};
    var fuser = (freq.messages && freq.messages[1] && freq.messages[1].content) || [];
    var ftxt = (fuser[0] && fuser[0].text) || "";
    var fimgs = fuser.filter(function(x){ return x.type === "image_url"; });
    window.__check("field request includes imagery over time dates", ftxt.indexOf("SAME-AREA IMAGERY OVER TIME") >= 0 && ftxt.indexOf("2016-03-01") >= 0 && ftxt.indexOf("2026-01-23") >= 0, ftxt.slice(0, 200));
    window.__check("field request includes terrain horizon + clues", ftxt.indexOf("TERRAIN HORIZON PROFILE") >= 0 && ftxt.indexOf("120°") >= 0 && ftxt.indexOf("USER-PROVIDED CLUES") >= 0 && ftxt.indexOf("Kanbalu") >= 0, ftxt.slice(0, 200));
    window.__check("field request attaches context+detail+timeline+horizon+frame", fimgs.length >= 5 && ftxt.indexOf("IMAGERY OVER TIME around the candidate") >= 0 && ftxt.indexOf("TERRAIN HORIZON PROFILE from Copernicus DEM") >= 0, fimgs.length);
    var card = document.querySelector("#fieldOut .fc-card");
    window.__check("field card shows timeline + horizon evidence", card.querySelectorAll(".fc-evi img").length === 2 && card.querySelectorAll(".fc-evi figcaption").length === 2, card.querySelectorAll(".fc-evi img").length);
    window.__check("field card facts list dates + horizon", card.textContent.indexOf("2016-03-01 → 2026-01-23") >= 0 && card.textContent.indexOf("2.73° @ 8.34 km") >= 0, card.textContent.slice(0, 220));
    // verdict
    document.getElementById("btnVerdict").click();
    await window.__wait(function(){ return document.querySelectorAll("#verdictOut .vd-head").length === 1 && document.getElementById("btnVerdict").disabled === false; }, 25000);
    await window.__wait(function(){ return document.querySelectorAll("#verdictOut img.vd-snap").length === 1; }, 8000);
    var vreq = window.__vdReq || {};
    var vuser = (vreq.messages && vreq.messages[1] && vreq.messages[1].content) || [];
    var vtxt = (vuser[0] && vuser[0].text) || "";
    var vimgs = vuser.filter(function(x){ return x.type === "image_url"; });
    window.__check("verdict request asks for VERDICT_JSON", String((vreq.messages && vreq.messages[0] && vreq.messages[0].content) || "").indexOf("VERDICT_JSON") >= 0);
    window.__check("verdict request carries field result + clues + terrain + dates", vtxt.indexOf("field check: yes, match 84/100") >= 0 && vtxt.indexOf("Kanbalu") >= 0 && vtxt.indexOf("TERRAIN HORIZON at the best candidate") >= 0 && vtxt.indexOf("2016-03-01") >= 0, vtxt.slice(0, 260));
    window.__check("verdict request attaches satellite + timeline + horizon + frame", vimgs.length >= 4 && vtxt.indexOf("Satellite image around the best candidate") >= 0 && vtxt.indexOf("Imagery over time at the best candidate") >= 0 && vtxt.indexOf("Terrain horizon profile from the best candidate") >= 0, vimgs.length);
    var vcard = document.querySelector("#verdictOut .fc-card");
    window.__check("verdict request includes recent NASA HLS line + image", vtxt.indexOf("RECENT SATELLITE (NASA HLS") >= 0 && vtxt.indexOf("2026-12-19") >= 0 && vtxt.indexOf("Recent satellite image (NASA HLS") >= 0, vtxt.slice(0, 200));
    window.__check("verdict card shows recent satellite image", vcard.querySelectorAll("img.vd-hls").length === 1 && /^data:image\/jpeg/.test(vcard.querySelector("img.vd-hls").getAttribute("src")) && vcard.textContent.indexOf("Newest daily true-color available: 2026-12-19") >= 0, vcard.querySelector("img.vd-hls") ? "img" : "none");
    window.__check("verdict card shows coordinates + radius + confidence", vcard.querySelector(".vd-coord").textContent === "23.217540, 95.781720" && vcard.querySelector(".vd-chip.prec").textContent === "±25 m" && vcard.querySelector(".vd-chip.medium") !== null, vcard.querySelector(".vd-head").textContent);
    window.__check("verdict card has snapshot with accuracy circle", /^data:image\/jpeg/.test(document.querySelector("#verdictOut img.vd-snap").getAttribute("src")), (document.querySelector("#verdictOut img.vd-snap").getAttribute("src") || "").slice(0, 30));
    window.__check("verdict card lists why / checks / limits / next", vcard.querySelectorAll(".vd-list:not(.lim):not(.next) li").length === 3 && vcard.querySelectorAll(".vd-checks li").length === 4 && vcard.querySelectorAll(".vd-checks .vd-st.pass").length === 2 && vcard.querySelectorAll(".vd-checks .vd-st.partial").length === 1 && vcard.querySelectorAll(".vd-checks .vd-st.fail").length === 1 && vcard.querySelectorAll(".vd-list.lim li").length === 2 && vcard.querySelectorAll(".vd-list.next li").length === 1, vcard.querySelectorAll(".vd-checks li").length);
    window.__check("verdict card has no raw VERDICT_JSON", vcard.textContent.indexOf("VERDICT_JSON") < 0 && vcard.textContent.indexOf("Road segment south-west") >= 0);
    window.__check("verdict added as first candidate", document.querySelectorAll("#candRow .chip").length === 2 && document.querySelector("#candRow .chip").textContent.indexOf("23.217540, 95.781720") >= 0, document.getElementById("candRow").textContent);
    window.__check("verdict status done", document.getElementById("verdictStatus").textContent.indexOf("Verdict ready") >= 0, document.getElementById("verdictStatus").textContent);
    document.querySelector('.lang-switch button[data-lang="my"]').click();
    await __sleep(80);
    var vcardMy = document.querySelector("#verdictOut .fc-card");
    window.__check("burmese labels rerender verdict", vcardMy && vcardMy.textContent.indexOf("အဘယ်ကြောင့် ဤနေရာသည် အကောင်းဆုံး ကိုက်ညီသလဲ") >= 0 && vcardMy.textContent.indexOf("တိကျမှု၏ ကန့်သတ်ချက်များ") >= 0 && document.getElementById("btnVerdict").textContent === "တည်နေရာ အတည်ပြု ဆုံးဖြတ်ချက်", vcardMy && vcardMy.textContent.slice(0, 160));
    document.getElementById("btnVerdictClear").click();
    window.__check("verdict clear hides panel", !document.getElementById("verdictWrap").classList.contains("on") && document.querySelectorAll("#verdictOut .fc-card").length === 0);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["astra_extras"] = (SEED_RELAY, r"""
// R28: audio transcription, date picker + swipe, 360 panorama, live accuracy circle, history
(function(){
  var RealImage = window.Image;
  var fakeData = null;
  try{
    var c = document.createElement("canvas"); c.width = 256; c.height = 256;
    var g = c.getContext("2d");
    g.fillStyle = "#5b6b4a"; g.fillRect(0, 0, 256, 256);
    g.fillStyle = "#b99a6b"; g.fillRect(60, 50, 90, 70);
    fakeData = c.toDataURL("image/jpeg", 0.7);
  }catch(e){}
  function FakeImage(){
    var im = new RealImage();
    var realSrc = "";
    try{
      Object.defineProperty(im, "src", {
        configurable: true,
        get: function(){ return realSrc; },
        set: function(v){
          realSrc = String(v);
          var fake = fakeData && /wayback\.maptiles\.arcgis\.com|arcgisonline\.com|gibs\.earthdata\.nasa\.gov/.test(realSrc);
          var d = Object.getOwnPropertyDescriptor(RealImage.prototype, "src");
          d.set.call(im, fake ? fakeData : realSrc);
        }
      });
    }catch(e){}
    return im;
  }
  FakeImage.prototype = RealImage.prototype;
  window.Image = FakeImage;
})();
window.__fcReq = null; window.__vdReq = null;
window.__trCalls = [];
window.__trProxy = [];
window.__trFailDirect = false;
window.__wbCalls = { meta: 0, elev: 0, cfg: 0, elevN: [] };
var WB_RELS = [
  ["101", "World Imagery (Wayback 2016-03-01)", "20160301", 0.5],
  ["202", "World Imagery (Wayback 2019-03-01)", "20190301", 0.5],
  ["303", "World Imagery (Wayback 2022-03-01)", "20220118", 0.5],
  ["404", "World Imagery (Wayback 2026-03-01)", "20260123", 0.34]
];
window.__mock = function(url, opts){
  url = String(url);
  if(url.indexOf("waybackconfig.json") >= 0){
    window.__wbCalls.cfg++;
    var cfg = {};
    WB_RELS.forEach(function(r){
      cfg[r[0]] = { itemTitle: r[1], itemURL: "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/" + r[0] + "/{level}/{row}/{col}", metadataLayerUrl: "https://metadata.test/World_Imagery_Metadata_" + r[0] + "/MapServer" };
    });
    return Promise.resolve(window.__json(cfg));
  }
  if(url.indexOf("metadata.test/") >= 0){
    window.__wbCalls.meta++;
    var rel = (url.match(/Metadata_(\d+)/) || [])[1];
    var row = WB_RELS.filter(function(r){ return r[0] === rel; })[0];
    var feats = row ? [{ attributes: { SRC_DATE: Number(row[2]), NICE_NAME: "Vivid", SRC_RES: row[3] } }] : [];
    return Promise.resolve(window.__json({ features: feats }));
  }
  if(url.indexOf("api.open-meteo.com/v1/elevation") >= 0){
    window.__wbCalls.elev++;
    var m = url.match(/latitude=([^&]+)/);
    var n = m ? m[1].split(",").length : 0;
    window.__wbCalls.elevN.push(n);
    var el = [];
    for(var i = 0; i < n; i++) el.push(i < 50 ? 200 : (i <= 70 ? 200 + (i - 50) * 20 : Math.max(200, 600 - (i - 70) * 20)));
    return Promise.resolve(window.__json({ elevation: el }));
  }
  if(url === "/api/proxy"){
    var ph = opts.headers || {};
    var up = String(ph["x-upstream-url"] || "");
    if(up.indexOf("/audio/transcriptions") >= 0){
      var dec = {};
      try{ dec = JSON.parse(decodeURIComponent(escape(atob(ph["x-upstream-headers"] || "")))); }catch(e){}
      var pbody = opts.body;
      return Promise.resolve(pbody && pbody.text ? pbody.text() : "").then(function(txt){
        window.__trProxy.push({ up: up, ct: String(ph["Content-Type"] || ""), auth: String(dec.Authorization || ""), innerCt: String(dec["Content-Type"] || ""), hasRiff: txt.indexOf("RIFF") >= 0, hasModel: txt.indexOf("whisper-1") >= 0 });
        return window.__json({ text: "ပရောက်စီ မှ စာသား", language: "burmese", duration: 0.3 });
      });
    }
    return Promise.resolve(window.__json({ error: { message: "unexpected proxy " + up } }, 500));
  }
  if(url.indexOf("/audio/transcriptions") >= 0){
    if(window.__trFailDirect) return Promise.reject(new TypeError("Failed to fetch"));
    var hdr = opts.headers || {};
    var rec = { url: url, ct: String(hdr["Content-Type"] || ""), auth: String(hdr["Authorization"] || ""), hasModel: false, hasRiff: false, fmt: "" };
    window.__trCalls.push(rec);
    var body = opts.body;
    return Promise.resolve(body && body.text ? body.text() : "").then(function(txt){
      rec.hasModel = txt.indexOf('name="model"') >= 0 && txt.indexOf("whisper-1") >= 0;
      rec.hasRiff = txt.indexOf("RIFF") >= 0 && txt.indexOf("WAVE") >= 0;
      rec.fmt = txt.indexOf("verbose_json") >= 0 ? "verbose_json" : "json";
      if(rec.fmt === "verbose_json"){
        return window.__json({ error: { message: "response_format verbose_json is not supported by this model" } }, 400);
      }
      return window.__json({ text: "ရွှေဘို မြစ်ကြီးနား လမ်း စက်သံ", language: "burmese", duration: 0.3 });
    });
  }
  if(url.indexOf("/api/geo?") >= 0){
    var type = (url.match(/[?&]type=([a-z]+)/) || [])[1];
    if(type === "reverse") return Promise.resolve(window.__json({ displayName: "Hlwe Seik, Kanbalu, Sagaing Region, Myanmar", name: "", category: "place", type: "village", address: { village: "Hlwe Seik", town: "", city: "", county: "Kanbalu", state: "Sagaing Region", country: "Myanmar", country_code: "mm" } }));
    if(type === "wiki") return Promise.resolve(window.__json({ items: [] }));
    if(type === "poi") return Promise.resolve(window.__json({ items: [{ name: "Hlwe Seik", nameEn: "", category: "place", distM: 120, lat: 23.21762, lon: 95.78187 }] }));
    return Promise.resolve(window.__json({ items: [] }));
  }
  if(url.indexOf("gibs.earthdata.nasa.gov") >= 0){
    return Promise.resolve(new Response("<Domains><DimensionDomain><ows:Identifier>time</ows:Identifier><Domain>2026-11-01/2026-12-19/P1D</Domain></DimensionDomain></Domains>", { status: 200, headers: { "Content-Type": "application/xml" } }));
  }
  if(url.indexOf("/chat/completions") >= 0){
    var body = {}; try{ body = JSON.parse(String(opts.body || "{}")); }catch(e){}
    var sys = String((body.messages && body.messages[0] && body.messages[0].content) || "");
    if(sys.indexOf("FINAL LOCATION VERDICT") >= 0){
      window.__vdReq = body;
      var vt = "## Verdict\nThe road segment south-west of the village is the best match.\n\nVERDICT_JSON: {\"lat\":23.21754,\"lon\":95.78172,\"label\":\"Hlwe Seik · Shwebo–Myitkyina Road\",\"precisionM\":25,\"confidence\":\"medium\",\"whyBest\":[\"roof cluster matches\",\"ridgeline matches the panorama\",\"track visible on 2026 imagery\"],\"checks\":[{\"name\":\"field check\",\"status\":\"pass\",\"note\":\"roofs match\"},{\"name\":\"imagery over time\",\"status\":\"pass\",\"note\":\"stable across dates\"},{\"name\":\"terrain horizon\",\"status\":\"partial\",\"note\":\"close\"},{\"name\":\"caption/speech clues\",\"status\":\"fail\",\"note\":\"no place name\"}],\"limits\":[\"estimated area, not a confidence interval\",\"filming date unverified\"],\"nextSteps\":[\"check the bend on 2024 imagery\"],\"summary\":\"Road segment south-west of Hlwe Seik.\"}";
      return Promise.resolve(window.__json({ choices: [{ message: { content: vt } }] }));
    }
    if(sys.indexOf("FIELD CHECK") >= 0){
      window.__fcReq = body;
      var ft = "## Field check\nConsistent.\n\nFIELD_JSON: {\"consistent\":\"yes\",\"matchScore\":84,\"evidence\":[\"roof cluster matches\",\"ridgeline fits\"],\"mismatches\":[],\"refined\":null,\"confidence\":\"medium\",\"summary\":\"Consistent with the frames.\"}";
      return Promise.resolve(window.__json({ choices: [{ message: { content: ft } }] }));
    }
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nRoadside village.\nCANDIDATES_JSON: [{\"lat\":23.21762,\"lon\":95.78187,\"label\":\"Hlwe Seik\",\"confidence\":\"medium\"}]" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
function __sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }
function __mkWav(sec, freq, sr){
  var n = Math.floor(sec * sr), buf = new ArrayBuffer(44 + n * 2), dv = new DataView(buf);
  function ws(o, s){ for(var i = 0; i < s.length; i++) dv.setUint8(o + i, s.charCodeAt(i)); }
  ws(0, "RIFF"); dv.setUint32(4, 36 + n * 2, true); ws(8, "WAVE"); ws(12, "fmt ");
  dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, sr, true); dv.setUint32(28, sr * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  ws(36, "data"); dv.setUint32(40, n * 2, true);
  for(var i = 0; i < n; i++){ dv.setInt16(44 + i * 2, Math.round(Math.sin(2 * Math.PI * freq * i / sr) * 12000), true); }
  return buf;
}
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.querySelectorAll("#candRow .chip").length === 1; }, 12000);
    document.getElementById("coordInput").value = "23.21762, 95.78187";
    document.getElementById("btnGo").click();
    await __sleep(120);
    // --- 1) audio transcription ---
    document.getElementById("btnTranscribe").click();
    await __sleep(40);
    window.__check("transcribe on an image file reports no audio", document.getElementById("transStatus").className.indexOf("err") >= 0 && document.getElementById("transStatus").textContent.indexOf("no audio track") >= 0, document.getElementById("transStatus").textContent);
    var wav = __mkWav(0.3, 440, 16000);
    var file = new File([wav], "clip.wav", { type: "audio/wav" });
    var dt = new DataTransfer(); dt.items.add(file);
    var ai = document.getElementById("audioInput");
    Object.defineProperty(ai, "files", { value: dt.files, configurable: true });
    ai.dispatchEvent(new Event("change", { bubbles: true }));
    await window.__wait(function(){ var s = document.getElementById("transStatus"); return s && s.className.indexOf("ok") >= 0; }, 15000);
    var tst = document.getElementById("transStatus").textContent;
    var calls = window.__trCalls;
    window.__check("transcribe uploads multipart WAV to /audio/transcriptions", calls.length >= 1 && /\/audio\/transcriptions$/.test(calls[0].url) && calls[0].auth === "Bearer sk-test-relay" && calls[0].ct.indexOf("multipart/form-data; boundary=") === 0 && calls[0].hasModel && calls[0].hasRiff, JSON.stringify(calls[0] || {}).slice(0, 200));
    window.__check("transcribe falls back from verbose_json on 400", calls.length === 2 && calls[0].fmt === "verbose_json" && calls[1].fmt === "json" && calls[1].hasRiff, calls.map(function(x){ return x.fmt; }).join(","));
    var clueVal = document.getElementById("clues").value;
    window.__check("transcript added to clues box + status ok", clueVal.indexOf("ရွှေဘို") >= 0 && tst.indexOf("Transcript ready") >= 0, tst + " | " + clueVal);
    // second clip: direct request fails -> retried through this site's /api/proxy (multipart preserved)
    window.__trFailDirect = true;
    var wav2 = __mkWav(0.3, 660, 16000);
    var file2 = new File([wav2], "clip2.wav", { type: "audio/wav" });
    var dt2 = new DataTransfer(); dt2.items.add(file2);
    Object.defineProperty(ai, "files", { value: dt2.files, configurable: true });
    ai.dispatchEvent(new Event("change", { bubbles: true }));
    await window.__wait(function(){ return window.__trProxy.length === 1 && document.getElementById("transStatus").className.indexOf("ok") >= 0 && document.getElementById("clues").value.indexOf("ပရောက်စီ") >= 0; }, 15000);
    var prx = window.__trProxy[0] || {};
    window.__check("transcribe falls back to /api/proxy with multipart intact", prx.auth === "Bearer sk-test-relay" && prx.innerCt.indexOf("multipart/form-data; boundary=") === 0 && prx.ct.indexOf("multipart/form-data; boundary=") === 0 && prx.hasRiff && prx.hasModel, JSON.stringify(prx).slice(0, 200));
    window.__check("second transcript appended below the first", document.getElementById("clues").value.indexOf("ရွှေဘို") >= 0 && document.getElementById("clues").value.indexOf("ပရောက်စီ") > document.getElementById("clues").value.indexOf("ရွှေဘို"), document.getElementById("clues").value.slice(0, 80));
    window.__trFailDirect = false;
    // --- 2) imagery date picker + swipe compare ---
    document.getElementById("btnImageryTime").click();
    await window.__wait(function(){ return document.querySelectorAll("#timeOut .it-shot").length === 4 && document.getElementById("btnImageryTime").disabled === false; }, 15000);
    window.__check("imagery date picker lists the releases", document.querySelectorAll("#itFrom option").length === 5 && document.querySelectorAll("#itTo option").length === 5, document.querySelectorAll("#itFrom option").length);
    document.getElementById("itFrom").value = "101";
    document.getElementById("itTo").value = "404";
    document.getElementById("btnTimeRun").click();
    await window.__wait(function(){ return document.querySelectorAll("#timeOut .it-shot").length === 2 && document.getElementById("btnTimeRun").disabled === false && document.querySelectorAll("#timeOut .it-swipe").length === 1; }, 15000);
    var shots2 = Array.prototype.slice.call(document.querySelectorAll("#timeOut .it-shot")).map(function(x){ return x.textContent; }).join(" / ");
    window.__check("date picker loads the chosen two releases", shots2.indexOf("2016-03-01") >= 0 && shots2.indexOf("2026-01-23") >= 0 && shots2.indexOf("2019-03-01") < 0, shots2);
    var sw = document.getElementById("itSw");
    window.__check("swipe compare shows both dated images", !!sw && sw.querySelectorAll("img").length === 2 && sw.querySelector(".it-sw-lbl.l").textContent === "2016-03-01" && sw.querySelector(".it-sw-lbl.r").textContent === "2026-01-23" && /^data:image\/jpeg/.test(sw.querySelector("img.it-sw-a").getAttribute("src")) && /^data:image\/jpeg/.test(sw.querySelector("img.it-sw-b").getAttribute("src")), sw ? sw.querySelector(".it-sw-lbl.l").textContent + " | " + sw.querySelector(".it-sw-lbl.r").textContent : "none");
    var rng = document.getElementById("itSwRange");
    rng.value = "80"; rng.dispatchEvent(new Event("input", { bubbles: true }));
    window.__check("swipe slider moves the divider", sw.style.getPropertyValue("--split") === "80%", sw.style.getPropertyValue("--split"));
    var sa = document.getElementById("itSwA"); sa.value = "1"; sa.dispatchEvent(new Event("change", { bubbles: true }));
    await __sleep(80);
    window.__check("swipe selector swaps left/right dates", document.querySelector("#itSw .it-sw-lbl.l").textContent === "2026-01-23" && document.querySelector("#itSw .it-sw-lbl.r").textContent === "2016-03-01", document.querySelector("#itSw .it-sw-lbl.l").textContent + " | " + document.querySelector("#itSw .it-sw-lbl.r").textContent);
    // --- 3) 360 panorama ---
    document.getElementById("tnDist").value = "15";
    document.getElementById("tnEye").value = "2";
    var elevBefore = window.__wbCalls.elev;
    document.getElementById("btnPano").click();
    await window.__wait(function(){ return document.querySelectorAll("#panoOut img.it-img").length === 1 && document.getElementById("btnPano").disabled === false; }, 15000);
    var pst = document.getElementById("panoStatus").textContent;
    var pout = document.getElementById("panoOut").textContent;
    window.__check("panorama samples 6 chunks of 100 points", window.__wbCalls.elev - elevBefore === 6 && window.__wbCalls.elevN.slice(-6).every(function(n){ return n === 100; }), window.__wbCalls.elevN.slice(-6).join(","));
    window.__check("panorama finds highest skyline bearing", pst.indexOf("18.28") >= 0 && pst.indexOf("030° NE") >= 0 && pst.indexOf("0.12 km") >= 0, pst);
    window.__check("panorama chart + stats rendered", /^data:image\/jpeg/.test(document.querySelector("#panoOut img.it-img").getAttribute("src")) && document.querySelectorAll("#panoOut .tn-stat").length === 4 && pout.indexOf("NE") >= 0, pout.slice(0, 160));
    // --- 4) field check + verdict with panorama + live map circle ---
    document.getElementById("btnFieldCheck").click();
    await window.__wait(function(){ return document.querySelectorAll("#fieldOut .fc-card").length === 1 && document.getElementById("btnFieldCheck").disabled === false; }, 25000);
    document.getElementById("btnVerdict").click();
    await window.__wait(function(){ return document.querySelectorAll("#verdictOut .vd-head").length === 1 && document.getElementById("btnVerdict").disabled === false; }, 25000);
    var vreq = window.__vdReq || {};
    var vuser = (vreq.messages && vreq.messages[1] && vreq.messages[1].content) || [];
    var vtxt = (vuser[0] && vuser[0].text) || "";
    var vimgs = vuser.filter(function(x){ return x.type === "image_url"; });
    window.__check("verdict request includes 360 panorama + transcribed clue", vtxt.indexOf("360° HORIZON PANORAMA at the best candidate") >= 0 && vtxt.indexOf("highest skyline") >= 0 && vtxt.indexOf("ရွှေဘို") >= 0 && vimgs.length >= 6, vtxt.slice(0, 220));
    window.__check("verdict request includes recent NASA HLS line + image", vtxt.indexOf("RECENT SATELLITE (NASA HLS") >= 0 && vtxt.indexOf("2026-12-19") >= 0 && vtxt.indexOf("Recent satellite image (NASA HLS") >= 0 && vimgs.length >= 6, vimgs.length);
    var vcard = document.querySelector("#verdictOut .fc-card");
    window.__check("verdict card shows panorama chart", vcard.querySelectorAll("img.vd-pano").length === 1 && /^data:image\/jpeg/.test(vcard.querySelector("img.vd-pano").getAttribute("src")) && vcard.querySelector(".vd-pano-line").textContent.indexOf("18.28°") >= 0, vcard.querySelector(".vd-pano-line") ? vcard.querySelector(".vd-pano-line").textContent : "none");
    window.__check("verdict card shows recent satellite image", vcard.querySelectorAll("img.vd-hls").length === 1 && vcard.textContent.indexOf("Newest daily true-color available: 2026-12-19") >= 0, vcard.querySelector("img.vd-hls") ? "img" : "none");
    var cbtn = vcard.querySelector(".vd-circle");
    window.__check("verdict card has show-area-on-map button", !!cbtn && cbtn.textContent === "Show ± area on map", cbtn && cbtn.textContent);
    cbtn.click();
    await window.__wait(function(){ return !!document.getElementById("accCircle"); }, 8000);
    var acc = document.getElementById("accCircle");
    var accW = acc ? parseFloat(acc.style.width) : 0;
    window.__check("accuracy circle drawn on live map", !!acc && acc.querySelector(".acc-lbl").textContent === "±25 m" && accW > 20, acc ? acc.style.width + " " + acc.querySelector(".acc-lbl").textContent : "none");
    window.__check("show-area button toggles label", document.querySelector("#verdictOut .vd-circle").textContent === "Hide ± area on map", document.querySelector("#verdictOut .vd-circle").textContent);
    document.querySelector("#verdictOut .vd-circle").click();
    await __sleep(80);
    window.__check("accuracy circle removed when toggled off", !document.getElementById("accCircle") && document.querySelector("#verdictOut .vd-circle").textContent === "Show ± area on map");
    // --- 4b) reports + JSON export carry the new evidence ---
    var origOpen = window.open;
    window.open = function(){ return { document: { open:function(){}, write:function(h){ window.__repHtml = h; }, close:function(){} } }; };
    document.getElementById("btnPrint").click();
    await window.__wait(function(){ return !!window.__repHtml; }, 15000);
    window.open = origOpen;
    var rh = window.__repHtml || "";
    window.__check("HTML report has verdict, panorama, imagery and clues", rh.indexOf("360° horizon panorama") >= 0 && (rh.indexOf("Highest 18.28°") >= 0 || rh.indexOf("Highest horizon 18.28°") >= 0) && rh.indexOf("Location verdict") >= 0 && rh.indexOf("Imagery over time") >= 0 && rh.indexOf("ရွှေဘို") >= 0, rh.length);
    Object.defineProperty(navigator, "clipboard", { value: { writeText: function(t){ window.__repTxt = t; return Promise.resolve(); } }, configurable: true });
    document.getElementById("btnCopyReport").click();
    await window.__wait(function(){ return !!window.__repTxt; }, 8000);
    var rt = window.__repTxt || "";
    window.__check("text report lists panorama + verdict + clues", rt.indexOf("360° horizon panorama") >= 0 && rt.indexOf("Highest horizon 18.28°") >= 0 && rt.indexOf("Location verdict") >= 0 && rt.indexOf("±25 m") >= 0 && rt.indexOf("ရွှေဘို") >= 0, rt.slice(0, 160));
    var origCU = URL.createObjectURL;
    URL.createObjectURL = function(b){ if(b && b.type === "application/json") window.__jsonBlob = b; return origCU.call(URL, b); };
    document.getElementById("btnExport").click();
    await __sleep(80);
    var jrep = null;
    try{ jrep = window.__jsonBlob ? JSON.parse(await window.__jsonBlob.text()) : null; }catch(e){}
    URL.createObjectURL = origCU;
    window.__check("JSON export includes transcript, panorama, custom dates, verdict pano", !!jrep && jrep.transcript && jrep.transcript.text.indexOf("ပရောက်စီ") >= 0 && jrep.panorama && jrep.panorama.maxAngle === 18.28 && jrep.imageryTime && jrep.imageryTime.custom === true && jrep.verdict && jrep.verdict.pano && jrep.verdict.pano.maxAngle === 18.28, jrep ? JSON.stringify({ tr: !!(jrep.transcript), pn: jrep.panorama && jrep.panorama.maxAngle, cust: jrep.imageryTime && jrep.imageryTime.custom, vp: jrep.verdict && jrep.verdict.pano && jrep.verdict.pano.maxAngle }) : "none");
    window.__check("JSON export + report carry the verdict's recent HLS image", !!jrep && jrep.verdict && jrep.verdict.hls && jrep.verdict.hls.date === "2026-12-19" && rh.indexOf("Recent satellite — NASA HLS 30 m") >= 0 && rt.indexOf("Recent satellite — NASA HLS 30 m: Newest daily true-color available: 2026-12-19") >= 0, jrep && jrep.verdict && jrep.verdict.hls ? JSON.stringify(jrep.verdict.hls) : "none");
    // --- 5) history keeps clues + verdict + dates, and restores them ---
    var hist = [];
    try{ hist = JSON.parse(localStorage.getItem("arrpay2.history.v1") || "[]"); }catch(e){}
    var h0 = hist[0] || {};
    window.__check("history entry stores clues + verdict + dates", hist.length >= 1 && String(h0.clues || "").indexOf("ရွှေဘို") >= 0 && h0.verdict && h0.verdict.lat === 23.21754 && h0.verdict.precisionM === 25 && Array.isArray(h0.imageryDates) && h0.imageryDates.length === 2 && h0.verdict.pano && h0.verdict.pano.maxAngle === 18.28, JSON.stringify({ n: hist.length, clues: h0.clues, lat: h0.verdict && h0.verdict.lat, dates: h0.imageryDates }).slice(0, 180));
    document.getElementById("btnHistory").click();
    await __sleep(80);
    var item = document.querySelector("#historyList .hist-item");
    window.__check("history list shows verdict summary", !!item && item.textContent.indexOf("±25 m") >= 0 && item.textContent.indexOf("23.21754") >= 0, item ? item.textContent.slice(0, 160) : "none");
    var cl = document.getElementById("clues"); cl.value = "changed"; cl.dispatchEvent(new Event("input", { bubbles: true }));
    document.getElementById("btnVerdictClear").click();
    window.__check("verdict cleared before restore", document.querySelectorAll("#verdictOut .vd-head").length === 0);
    document.querySelector("#historyList .hist-item .hist-acts button").click();
    await __sleep(100);
    window.__check("restore brings back clues + verdict", document.getElementById("clues").value.indexOf("ရွှေဘို") >= 0 && document.querySelectorAll("#verdictOut .vd-head").length === 1 && document.querySelector("#verdictOut .vd-coord").textContent === "23.217540, 95.781720", document.getElementById("clues").value.slice(0, 60));
    // --- 6) terrain clear also clears panorama ---
    document.getElementById("btnTerrainClear").click();
    window.__check("terrain clear removes panorama too", document.querySelectorAll("#panoOut img").length === 0 && !document.getElementById("terrainWrap").classList.contains("on"));
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["recent_hls"] = (SEED_RELAY, r"""
// R29: Esri freshness line, NASA GIBS HLS recent satellite panel, HLS map layer, reports/history
(function(){
  var RealImage = window.Image;
  var fakeData = null, blankData = null;
  try{
    var c = document.createElement("canvas"); c.width = 256; c.height = 256;
    var g = c.getContext("2d");
    g.fillStyle = "#5b6b4a"; g.fillRect(0, 0, 256, 256);
    g.fillStyle = "#b99a6b"; g.fillRect(60, 50, 90, 70);
    fakeData = c.toDataURL("image/jpeg", 0.7);
    var c2 = document.createElement("canvas"); c2.width = 256; c2.height = 256;
    blankData = c2.toDataURL("image/png");
  }catch(e){}
  window.__hlsTileUrls = [];
  function FakeImage(){
    var im = new RealImage();
    var realSrc = "";
    try{
      Object.defineProperty(im, "src", {
        configurable: true,
        get: function(){ return realSrc; },
        set: function(v){
          realSrc = String(v);
          var d = Object.getOwnPropertyDescriptor(RealImage.prototype, "src");
          if(/gibs\.earthdata\.nasa\.gov/.test(realSrc)){
            window.__hlsTileUrls.push(realSrc);
            d.set.call(im, /\/2026-12-(19|18)\//.test(realSrc) ? blankData : fakeData);
          } else if(fakeData && /wayback\.maptiles\.arcgis\.com|arcgisonline\.com/.test(realSrc)){
            d.set.call(im, fakeData);
          } else {
            d.set.call(im, realSrc);
          }
        }
      });
    }catch(e){}
    return im;
  }
  FakeImage.prototype = RealImage.prototype;
  window.Image = FakeImage;
})();
window.__wbCalls = { meta: 0, elev: 0, cfg: 0 };
var WB_RELS = [
  ["101", "World Imagery (Wayback 2016-03-01)", "20160301", 0.5],
  ["202", "World Imagery (Wayback 2019-03-01)", "20190301", 0.5],
  ["303", "World Imagery (Wayback 2022-03-01)", "20220118", 0.5],
  ["404", "World Imagery (Wayback 2026-03-01)", "20260123", 0.34]
];
window.__mock = function(url, opts){
  url = String(url);
  if(url.indexOf("waybackconfig.json") >= 0){
    window.__wbCalls.cfg++;
    var cfg = {};
    WB_RELS.forEach(function(r){
      cfg[r[0]] = { itemTitle: r[1], itemURL: "https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/" + r[0] + "/{level}/{row}/{col}", metadataLayerUrl: "https://metadata.test/World_Imagery_Metadata_" + r[0] + "/MapServer" };
    });
    return Promise.resolve(window.__json(cfg));
  }
  if(url.indexOf("metadata.test/") >= 0){
    window.__wbCalls.meta++;
    var rel = (url.match(/Metadata_(\d+)/) || [])[1];
    var row = WB_RELS.filter(function(r){ return r[0] === rel; })[0];
    var feats = row ? [{ attributes: { SRC_DATE: Number(row[2]), NICE_NAME: "Vivid", SRC_RES: row[3] } }] : [];
    return Promise.resolve(window.__json({ features: feats }));
  }
  if(url.indexOf("gibs.earthdata.nasa.gov") >= 0){
    window.__hlsDomain = (window.__hlsDomain || 0) + 1;
    return Promise.resolve(new Response("<Domains><DimensionDomain><ows:Identifier>time</ows:Identifier><Domain>2026-11-01/2026-12-19/P1D</Domain></DimensionDomain></Domains>", { status: 200, headers: { "Content-Type": "application/xml" } }));
  }
  if(url.indexOf("/chat/completions") >= 0){
    return Promise.resolve(window.__json({ choices: [{ message: { content: "## Summary\nRoadside village.\nCANDIDATES_JSON: [{\"lat\":23.21762,\"lon\":95.78187,\"label\":\"Hlwe Seik\",\"confidence\":\"medium\"}]" } }] }));
  }
  return Promise.resolve(window.__json({ error: { message: "unexpected " + url } }, 500));
};
function __sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }
function __baseTiles(){
  return Array.prototype.slice.call(document.querySelectorAll("#mapCur img.tile:not(.labels)"));
}
(async function(){
  try{
    await window.__uploadImage();
    await window.__wait(function(){ var p = document.getElementById("aiPanel"); return p && p.style.display !== "none" && document.querySelectorAll("#framesGrid .frame").length >= 1; }, 8000);
    document.getElementById("btnAnalyze").click();
    await window.__wait(function(){ return document.querySelectorAll("#candRow .chip").length === 1; }, 12000);
    document.getElementById("coordInput").value = "23.21762, 95.78187";
    document.getElementById("btnGo").click();
    await window.__wait(function(){ return document.getElementById("centerCoord").textContent.indexOf("23.2176") >= 0; }, 8000);
    // 1) Esri imagery over time shows the freshness line + shortcut button
    document.getElementById("btnImageryTime").click();
    await window.__wait(function(){ return document.querySelectorAll("#timeOut .it-shot").length === 4 && document.getElementById("btnImageryTime").disabled === false; }, 15000);
    var fresh = document.querySelector("#timeOut .it-fresh");
    var td = new Date();
    var todayIso = td.getUTCFullYear() + "-" + ("0" + (td.getUTCMonth() + 1)).slice(-2) + "-" + ("0" + td.getUTCDate()).slice(-2);
    window.__check("Esri panel states newest release + acquisition + today", !!fresh && fresh.textContent.indexOf("2026-03-01") >= 0 && fresh.textContent.indexOf("2026-01-23") >= 0 && fresh.textContent.indexOf(todayIso) >= 0 && !!fresh.querySelector("#btnHlsGo"), fresh ? fresh.textContent : "none");
    // 2) recent satellite panel via the shortcut button
    document.getElementById("btnHlsGo").click();
    await window.__wait(function(){ var st = document.getElementById("hlsStatus"); return document.querySelectorAll("#hlsOut img.it-img").length === 1 && document.getElementById("btnHlsRun").disabled === false && st.className.indexOf("fc-status") === 0 && st.textContent.indexOf("Recent satellite") >= 0; }, 15000);
    var hst = document.getElementById("hlsStatus").textContent;
    var hopts = Array.prototype.slice.call(document.querySelectorAll("#hlsDate option")).map(function(o){ return o.value + "|" + o.textContent; });
    window.__check("HLS skips blank days and picks the newest date with data", hst.indexOf("2026-12-17") >= 0 && hst.indexOf("4 dates") >= 0, hst);
    window.__check("HLS date picker lists latest + older dates", hopts.length === 4 && hopts[0] === "2026-12-17|Latest · 2026-12-17" && hopts[1] === "2026-12-16|2026-12-16" && hopts[3] === "2026-12-14|2026-12-14", hopts.join(" / "));
    var urls = window.__hlsTileUrls;
    window.__check("HLS probes the blank newest days first", urls.some(function(u){ return u.indexOf("/2026-12-19/") >= 0; }) && urls.some(function(u){ return u.indexOf("/2026-12-18/") >= 0; }) && urls.some(function(u){ return u.indexOf("/2026-12-17/") >= 0; }), urls.length);
    window.__check("HLS panel renders composed image + note + source", /^data:image\/jpeg/.test(document.querySelector("#hlsOut img.it-img").getAttribute("src")) && document.querySelector("#hlsOut .it-shot").textContent.indexOf("2026-12-17") >= 0 && document.querySelector("#hlsOut .it-shot").textContent.indexOf("30 m native") >= 0 && document.querySelector("#hlsOut").textContent.indexOf("Harmonized Landsat 8/9") >= 0 && !!document.getElementById("btnHlsMap"), document.querySelector("#hlsOut").textContent.slice(0, 140));
    window.__check("HLS tiles are z12 for the chosen date", urls.filter(function(u){ return u.indexOf("/2026-12-17/") >= 0; }).length >= 4 && urls.filter(function(u){ return u.indexOf("/2026-12-17/") >= 0; }).every(function(u){ return /\/GoogleMapsCompatible_Level12\/12\/\d+\/\d+\.png$/.test(u); }), urls.filter(function(u){ return u.indexOf("/2026-12-17/") >= 0; }).slice(0, 2).join(" "));
    // 3) pick an older date
    var hsel = document.getElementById("hlsDate");
    hsel.value = "2026-12-15"; hsel.dispatchEvent(new Event("change", { bubbles: true }));
    await window.__wait(function(){ return document.getElementById("hlsOut").textContent.indexOf("2026-12-15") >= 0 && document.getElementById("hlsStatus").textContent.indexOf("2026-12-15") >= 0 && document.getElementById("btnHlsRun").disabled === false; }, 15000);
    window.__check("choosing another HLS date reloads that date", document.querySelector("#hlsOut .it-shot").textContent.indexOf("2026-12-15") >= 0 && urls.some(function(u){ return u.indexOf("/2026-12-15/") >= 0; }), document.querySelector("#hlsOut .it-shot").textContent);
    // 4) map layer "Recent satellite (NASA HLS)"
    var ls = document.getElementById("layerSel");
    window.__check("layer picker offers Recent satellite (NASA HLS)", ls.querySelector("option[value='hls']") !== null && ls.querySelector("option[value='hls']").textContent.indexOf("NASA HLS") >= 0, ls.querySelector("option[value='hls']") ? ls.querySelector("option[value='hls']").textContent : "none");
    ls.value = "hls"; ls.dispatchEvent(new Event("change", { bubbles: true }));
    await window.__wait(function(){
      var ts = __baseTiles();
      return ts.length > 0 && ts.every(function(t){ return t.getAttribute("src").indexOf("gibs.earthdata.nasa.gov") >= 0; }) && ts.filter(function(t){ return t.complete && t.naturalWidth > 0; }).length >= 4;
    }, 15000);
    await __sleep(200);
    var mt = __baseTiles().map(function(t){ return t.getAttribute("src"); });
    var badge = document.getElementById("mapZoomLvl").textContent.trim();
    var credit = document.getElementById("mapCredit").textContent;
    window.__check("HLS map layer requests z12 tiles for the newest date", mt.length >= 4 && mt.every(function(u){ return u.indexOf("gibs.earthdata.nasa.gov") >= 0 && u.indexOf("/2026-12-17/") >= 0 && /\/12\/\d+\/\d+\.png$/.test(u); }), mt[0] || "none");
    window.__check("HLS layer caps at z12 and upscales x4 at zoom 14", badge === "Zoom 14 · ×4" && credit.indexOf("upscaled ×4") >= 0, badge + " | " + credit);
    window.__check("map credit names NASA HLS + date", credit.indexOf("NASA HLS") >= 0 && credit.indexOf("2026-12-17") >= 0, credit);
    ls.value = "sat"; ls.dispatchEvent(new Event("change", { bubbles: true }));
    await window.__wait(function(){
      var ts = __baseTiles();
      return ts.length > 0 && ts.every(function(t){ return t.getAttribute("src").indexOf("arcgisonline.com") >= 0; });
    }, 10000);
    window.__check("switching back to Esri satellite works", __baseTiles().length > 0 && document.getElementById("mapCredit").textContent.indexOf("Esri") >= 0, document.getElementById("mapCredit").textContent);
    // 5) "Show on map" in the HLS panel
    document.getElementById("btnHlsMap").click();
    await window.__wait(function(){ return document.getElementById("layerSel").value === "hls" && document.getElementById("mapZoomLvl").textContent.indexOf("Zoom 12") >= 0 && __baseTiles().length > 0; }, 10000);
    await __sleep(150);
    window.__check("Show on map switches to HLS layer at zoom 12", document.getElementById("mapZoomLvl").textContent.trim() === "Zoom 12" && document.getElementById("layerSel").value === "hls", document.getElementById("mapZoomLvl").textContent);
    // 6) reports + JSON + history
    var origOpen = window.open;
    window.open = function(){ return { document: { open:function(){}, write:function(h){ window.__repHtml = h; }, close:function(){} } }; };
    document.getElementById("btnPrint").click();
    await window.__wait(function(){ return !!window.__repHtml; }, 15000);
    window.open = origOpen;
    var rh = window.__repHtml || "";
    window.__check("HTML report has the recent satellite section", rh.indexOf("Recent satellite — NASA HLS") >= 0 && rh.indexOf("2026-12-15") >= 0 && rh.indexOf("Harmonized Landsat 8/9") >= 0, rh.length);
    Object.defineProperty(navigator, "clipboard", { value: { writeText: function(t){ window.__repTxt = t; return Promise.resolve(); } }, configurable: true });
    document.getElementById("btnCopyReport").click();
    await window.__wait(function(){ return !!window.__repTxt; }, 8000);
    var rt = window.__repTxt || "";
    window.__check("text report lists the recent satellite date", rt.indexOf("Recent satellite (NASA HLS): 2026-12-15") >= 0, rt.slice(0, 120));
    var origCU = URL.createObjectURL;
    URL.createObjectURL = function(b){ if(b && b.type === "application/json") window.__jsonBlob = b; return origCU.call(URL, b); };
    document.getElementById("btnExport").click();
    await __sleep(80);
    var jrep = null;
    try{ jrep = window.__jsonBlob ? JSON.parse(await window.__jsonBlob.text()) : null; }catch(e){}
    URL.createObjectURL = origCU;
    window.__check("JSON export includes the HLS block", !!jrep && jrep.hls && jrep.hls.date === "2026-12-15" && jrep.hls.resM === 30 && jrep.hls.z === 12 && Array.isArray(jrep.hls.dates) && jrep.hls.dates.length === 4, jrep && jrep.hls ? JSON.stringify(jrep.hls).slice(0, 160) : "none");
    var hist = [];
    try{ hist = JSON.parse(localStorage.getItem("arrpay2.history.v1") || "[]"); }catch(e){}
    var h0 = hist[0] || {};
    window.__check("history entry stores the HLS date", hist.length >= 1 && h0.hlsDate === "2026-12-15" && Array.isArray(h0.imageryDates) && h0.imageryDates.length === 4, JSON.stringify({ n: hist.length, hlsDate: h0.hlsDate, dates: h0.imageryDates }).slice(0, 140));
    // 7) Burmese re-render
    document.querySelector('.lang-switch button[data-lang="my"]').click();
    await __sleep(100);
    window.__check("Burmese UI translates the HLS panel + layer", document.getElementById("hlsBox").querySelector(".qa-title").textContent.indexOf("NASA HLS") >= 0 && document.getElementById("hlsBox").textContent.indexOf("တိမ်ဖုံးမှု") >= 0 && ls.querySelector("option[value='hls']").textContent.indexOf("NASA HLS") >= 0 && document.getElementById("btnHlsRun").textContent.indexOf("ယူရန်") >= 0, document.getElementById("btnHlsRun").textContent);
    // 8) clear removes the recent panel too
    document.getElementById("btnTimeClear").click();
    window.__check("Clear removes the HLS panel as well", document.querySelectorAll("#hlsOut img").length === 0 && !document.getElementById("timeWrap").classList.contains("on") && document.querySelectorAll("#hlsDate option").length <= 1, document.querySelectorAll("#hlsOut img").length);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")
# ---------------------------------------------------------------- R30 auth
AUTH_MOCK_JS = r"""
function sleep(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }
var M = window.__AUTH_M = window.__AUTH_M || { docs: {} };
window.__AUTH_LOG__ = [];
function jres(o, s){ return new Response(JSON.stringify(o), { status: s || 200, headers: { "Content-Type": "application/json" } }); }
function enc(o){
  var f = {};
  Object.keys(o).forEach(function(k){
    var v = o[k];
    if(v === null || v === undefined) return;
    if(typeof v === "string") f[k] = (k === "createdAt" || k === "lastLogin") ? { timestampValue: v } : { stringValue: v };
    else if(typeof v === "boolean") f[k] = { booleanValue: v };
    else if(typeof v === "number") f[k] = { integerValue: String(v) };
  });
  return f;
}
function dec(f){
  var o = {};
  Object.keys(f || {}).forEach(function(k){
    var v = f[k] || {};
    if(v.stringValue !== undefined) o[k] = v.stringValue;
    else if(v.timestampValue !== undefined) o[k] = v.timestampValue;
    else if(v.booleanValue !== undefined) o[k] = v.booleanValue;
    else if(v.integerValue !== undefined) o[k] = Number(v.integerValue);
  });
  return o;
}
function docRes(id){
  return { name: "projects/a365-qr/databases/(default)/documents/members/" + id, fields: enc(M.docs[id]) };
}
window.__mockFn = function(url, opts){
  opts = opts || {};
  url = String(url);
  if(opts.headers && opts.headers.Authorization) M.lastAuth = opts.headers.Authorization;
  if(url.indexOf("securetoken.googleapis.com/v1/token") >= 0){
    var who = "x@x";
    try{ who = JSON.parse(localStorage.getItem("arrpay2.auth.v1") || "{}").email || "x@x"; }catch(e){}
    return Promise.resolve(jres({ id_token: window.__authJwt(who), refresh_token: "rt-new", expires_in: "3600", user_id: "u-1" }, 200));
  }
  if(url.indexOf("firestore.googleapis.com") >= 0){
    var method = (opts.method || "GET").toUpperCase();
    var m = url.match(/\/documents\/members\/([^?]+)\?/);
    if(method === "GET" && m){
      var id = decodeURIComponent(m[1]);
      if(M.docs[id]) return Promise.resolve(jres(docRes(id), 200));
      return Promise.resolve(jres({ error: { code: 404, message: "NOT_FOUND" } }, 404));
    }
    if(method === "GET" && url.indexOf("/documents/members?") >= 0){
      var docs = Object.keys(M.docs).map(function(k){ return docRes(k); });
      return Promise.resolve(jres({ documents: docs }, 200));
    }
    if(method === "POST" && url.indexOf("/documents/members?documentId=") >= 0){
      var did = decodeURIComponent(url.split("documentId=")[1].split("&")[0]);
      if(M.docs[did]) return Promise.resolve(jres({ error: { code: 409, message: "ALREADY_EXISTS" } }, 409));
      M.docs[did] = dec(JSON.parse(opts.body || "{}").fields);
      return Promise.resolve(jres(docRes(did), 200));
    }
    if(method === "PATCH" && m){
      var pid = decodeURIComponent(m[1]);
      var mask = [];
      url.replace(/updateMask\.fieldPaths=([^&]+)/g, function(_, f){ mask.push(decodeURIComponent(f)); });
      var incoming = dec(JSON.parse(opts.body || "{}").fields);
      if(!M.docs[pid]) M.docs[pid] = { email: pid };
      Object.keys(incoming).forEach(function(k){ if(!mask.length || mask.indexOf(k) >= 0) M.docs[pid][k] = incoming[k]; });
      return Promise.resolve(jres(docRes(pid), 200));
    }
  }
  return Promise.resolve(jres({ error: { message: "unexpected " + url } }, 500));
};
(function(){
  var real = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = function(url, opts){
    url = String(url); opts = opts || {};
    window.__AUTH_LOG__.push({ url: url, method: (opts.method || "GET").toUpperCase(), body: opts.body ? String(opts.body) : "" });
    if(window.__mockFn) return window.__mockFn(url, opts);
    return real ? real(url, opts) : Promise.reject(new Error("no fetch"));
  };
})();
"""

AUTH_SEED_COMMON = AUTH_MOCK_JS + r"""
function __authJwt(email, exp){
  function b64(o){ return btoa(JSON.stringify(o)).replace(/=+$/,"").replace(/\+/g,"-").replace(/\//g,"_"); }
  return b64({alg:"none",typ:"JWT"}) + "." + b64({exp: exp || (Math.floor(Date.now()/1000)+3600), email: email, user_id: "u-" + String(email).split("@")[0]}) + ".sig";
}
window.__authJwt = __authJwt;
window.__AUTH_NEXT = null;
window.__GEO_AUTH_MOCK__ = { signIn: function(){ return Promise.resolve(window.__AUTH_NEXT); } };
"""

SEED_AUTH_GATE = AUTH_SEED_COMMON

SEED_AUTH_ADMIN = AUTH_SEED_COMMON + r"""
M.docs = {
  "moehtetthar.tky@gmail.com": { email:"moehtetthar.tky@gmail.com", name:"Mg Moe Htet Thar", photo:"", phone:"", status:"approved", role:"admin", createdAt:"2026-12-10T10:00:00Z", lastLogin:"2026-12-20T10:00:00Z" },
  "moehtetthar30@gmail.com": { email:"moehtetthar30@gmail.com", name:"Admin Two", photo:"", phone:"", status:"approved", role:"admin", createdAt:"2026-12-10T09:00:00Z" },
  "mama78785612@gmail.com": { email:"mama78785612@gmail.com", name:"Ma Ma", photo:"", phone:"", status:"approved", role:"member", createdAt:"2026-12-12T09:00:00Z" },
  "newbie@gmail.com": { email:"newbie@gmail.com", name:"", photo:"", phone:"", status:"pending", role:"member", createdAt:"2026-12-23T09:00:00Z" },
  "bad@gmail.com": { email:"bad@gmail.com", name:"Bad Guy", photo:"", phone:"", status:"blocked", role:"member", createdAt:"2026-12-22T09:00:00Z" }
};
try{
  localStorage.clear();
  localStorage.setItem("arrpay2.auth.v1", JSON.stringify({ idToken: __authJwt("moehtetthar.tky@gmail.com"), refreshToken: "rt-admin", uid: "u-admin", email: "moehtetthar.tky@gmail.com", name: "Mg Moe Htet Thar", photo: "", exp: Math.floor(Date.now()/1000)+3600 }));
}catch(e){}
"""

SEED_AUTH_SIGNOUT = AUTH_SEED_COMMON + r"""
M.docs = { "moehtetthar.tky@gmail.com": { email:"moehtetthar.tky@gmail.com", name:"Mg Moe Htet Thar", status:"approved", role:"admin", createdAt:"2026-12-10T10:00:00Z" } };
try{
  localStorage.clear();
  if(!sessionStorage.getItem("__auth_so")){
    localStorage.setItem("arrpay2.auth.v1", JSON.stringify({ idToken: __authJwt("moehtetthar.tky@gmail.com"), refreshToken: "rt", uid: "u-admin", email: "moehtetthar.tky@gmail.com", name: "Mg Moe Htet Thar", photo: "", exp: Math.floor(Date.now()/1000)+3600 }));
  }
}catch(e){}
"""

SEED_AUTH_DIRECT = AUTH_SEED_COMMON + r"""
window.__FB_CALLS__ = { popup: 0, signOut: 0, persistence: null, providerParams: null, apps: [] };
window.__FB_NEXT_ERR__ = null;
window.__FB_NEXT_USER__ = null;
window.__OPEN_LOG__ = [];
window.open = function(url){
  window.__OPEN_LOG__.push(String(url));
  return { closed: false, close: function(){}, focus: function(){} };
};
try{ localStorage.clear(); }catch(e){}
window.__GEO_AUTH_MOCK__ = null;
(function(){
  function App(name, opts){ this.name = name; this.options = opts; }
  var fb = {
    apps: [],
    initializeApp: function(cfg, name){
      var a = new App(name || "[DEFAULT]", cfg);
      fb.apps.push(a);
      window.__FB_CALLS__.apps.push({ name: a.name, authDomain: cfg && cfg.authDomain, projectId: cfg && cfg.projectId });
      return a;
    },
    auth: function(app){
      return {
        app: app,
        setPersistence: function(p){ window.__FB_CALLS__.persistence = p; return Promise.resolve(); },
        signInWithPopup: function(provider){
          window.__FB_CALLS__.popup++;
          window.__FB_CALLS__.providerParams = provider && provider.params ? provider.params : null;
          if(window.__FB_NEXT_ERR__){ var er = window.__FB_NEXT_ERR__; window.__FB_NEXT_ERR__ = null; return Promise.reject(er); }
          return Promise.resolve({ user: window.__FB_NEXT_USER__ });
        },
        signOut: function(){ window.__FB_CALLS__.signOut++; return Promise.resolve(); }
      };
    }
  };
  fb.auth.GoogleAuthProvider = function(){ this.params = null; this.setCustomParameters = function(p){ this.params = p; return this; }; };
  fb.auth.Auth = { Persistence: { NONE: "none", LOCAL: "local", SESSION: "session" } };
  window.firebase = fb;
})();
"""

SEED_AUTH_LINES = AUTH_SEED_COMMON + r"""
M.docs = {
  "moehtetthar.tky@gmail.com": { email:"moehtetthar.tky@gmail.com", name:"Mg Moe Htet Thar", photo:"", phone:"", status:"approved", role:"admin", createdAt:"2026-12-10T10:00:00Z" },
  "mama78785612@gmail.com": { email:"mama78785612@gmail.com", name:"Ma Ma", photo:"", phone:"", status:"approved", role:"member", createdAt:"2026-12-12T09:00:00Z" }
};
try{ localStorage.clear(); }catch(e){}
if(sessionStorage.getItem("__auth_lines") === "1"){
  try{ localStorage.setItem("arrpay2.auth.v1", JSON.stringify({ idToken: __authJwt("moehtetthar.tky@gmail.com"), refreshToken: "rt-admin", uid: "u-admin", email: "moehtetthar.tky@gmail.com", name: "Mg Moe Htet Thar", photo: "", exp: Math.floor(Date.now()/1000) + 3600 })); }catch(e){}
}
"""

SCENARIOS["auth_gate"] = (SEED_AUTH_GATE, r"""
(async function(){
  try{
    await __wait(function(){ return document.getElementById("btnGoogle") && !document.getElementById("btnGoogle").disabled && document.getElementById("authGate").style.display !== "none"; }, 8000);
    var locked = document.documentElement.classList.contains("auth-locked");
    window.__check("locked on load: app hidden, login gate shown", locked && getComputedStyle(document.querySelector(".wrap")).display === "none" && !document.getElementById("authGate").classList.contains("hidden") && document.getElementById("agTitle").textContent.indexOf("Sign in") >= 0 && document.getElementById("btnGoogle").textContent.indexOf("Sign in with Google") >= 0, document.getElementById("agTitle").textContent);
    window.__check("account chip hidden before sign-in", document.getElementById("acctRow").style.display === "none");
    window.__AUTH_NEXT = { idToken: __authJwt("newbie@gmail.com"), refreshToken: "rt-1", uid: "u-newbie", email: "newbie@gmail.com", name: "New Bie", photo: "" };
    document.getElementById("btnGoogle").click();
    await __wait(function(){ return document.getElementById("agStateTitle").textContent.indexOf("Waiting for approval") >= 0; }, 8000);
    window.__check("new account lands on the pending screen", document.documentElement.classList.contains("auth-locked") && document.getElementById("agPill").textContent.indexOf("Pending") >= 0 && document.getElementById("agAcct").textContent.indexOf("newbie@gmail.com") >= 0 && document.getElementById("agStateTitle").textContent.indexOf("Waiting for approval") >= 0, document.getElementById("agStateTitle").textContent);
    var post = window.__AUTH_LOG__.filter(function(x){ return x.method === "POST" && x.url.indexOf("/documents/members?documentId=newbie%40gmail.com") >= 0; });
    var pbody = post[0] ? JSON.parse(post[0].body) : {};
    window.__check("pending member doc is created (status pending, role member)", post.length === 1 && pbody.fields && pbody.fields.status.stringValue === "pending" && pbody.fields.role.stringValue === "member" && pbody.fields.email.stringValue === "newbie@gmail.com", post.length ? post[0].body.slice(0, 140) : "no POST");
    window.__check("Firestore calls used the Bearer ID token", M.lastAuth === "Bearer " + window.__AUTH_NEXT.idToken, M.lastAuth ? M.lastAuth.slice(0, 24) : "none");
    M.docs["newbie@gmail.com"].status = "blocked";
    await __wait(function(){ return document.getElementById("agStateTitle").textContent.indexOf("Access blocked") >= 0; }, 14000);
    window.__check("polling picks up the blocked state", document.documentElement.classList.contains("auth-locked") && document.getElementById("agPill").textContent.indexOf("Blocked") >= 0 && document.getElementById("agStateTitle").textContent.indexOf("Access blocked") >= 0);
    M.docs["newbie@gmail.com"].status = "approved";
    await __wait(function(){ return !document.documentElement.classList.contains("auth-locked"); }, 14000);
    window.__check("approved member unlocks automatically (no reload)", document.getElementById("authGate").classList.contains("hidden") && getComputedStyle(document.querySelector(".wrap")).display !== "none");
    window.__check("header shows account name, email, initial", document.getElementById("acctRow").style.display !== "none" && document.getElementById("acctName").textContent === "New Bie" && document.getElementById("acctMail").textContent === "newbie@gmail.com" && document.getElementById("acctIni").textContent === "N");
    window.__check("non-admin sees no Members button or Admin badge", document.getElementById("btnMembers").style.display === "none" && document.getElementById("acctAdmin").style.display === "none");
    window.__check("session persisted in localStorage", (function(){ try{ var s = JSON.parse(localStorage.getItem("arrpay2.auth.v1") || "null"); return !!s && s.email === "newbie@gmail.com" && s.refreshToken === "rt-1" && s.exp > Math.floor(Date.now()/1000); }catch(e){ return false; } })());
    document.querySelector('#authGate .lang-switch button[data-lang="my"]').click();
    await sleep(80);
    window.__check("Burmese UI on the unlocked header", document.getElementById("btnSignOut").textContent === "ထွက်ရန်", document.getElementById("btnSignOut").textContent);
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["auth_admin"] = (SEED_AUTH_ADMIN, r"""
(async function(){
  try{
    await __wait(function(){ return !document.documentElement.classList.contains("auth-locked"); }, 8000);
    window.__check("admin email unlocks immediately", document.getElementById("acctRow").style.display !== "none" && document.getElementById("acctName").textContent === "Mg Moe Htet Thar" && document.getElementById("acctMail").textContent === "moehtetthar.tky@gmail.com");
    window.__check("admin badge + Members button shown", document.getElementById("acctAdmin").style.display !== "none" && document.getElementById("btnMembers").style.display !== "none");
    var patchLogin = window.__AUTH_LOG__.filter(function(x){ return x.method === "PATCH" && x.url.indexOf("moehtetthar.tky%40gmail.com") >= 0 && x.url.indexOf("lastLogin") >= 0; });
    window.__check("admin lastLogin is patched", patchLogin.length >= 1);
    var s = JSON.parse(localStorage.getItem("arrpay2.auth.v1")); s.exp = 1; localStorage.setItem("arrpay2.auth.v1", JSON.stringify(s));
    document.getElementById("btnMembers").click();
    await __wait(function(){ return document.querySelectorAll("#memList .mem-row").length >= 5; }, 8000);
    var ref = window.__AUTH_LOG__.filter(function(x){ return x.url.indexOf("securetoken.googleapis.com/v1/token") >= 0; });
    var s2 = JSON.parse(localStorage.getItem("arrpay2.auth.v1"));
    window.__check("expired ID token is refreshed via securetoken", ref.length >= 1 && s2.exp > Math.floor(Date.now()/1000) + 1000 && s2.refreshToken === "rt-new", "calls=" + ref.length + " exp=" + (s2.exp || 0));
    window.__check("members modal opens with title + subtitle", !document.getElementById("memModal").classList.contains("hidden") && document.getElementById("memTitleEl").textContent === "Member management" && document.getElementById("btnMemAdd").textContent === "Add");
    window.__check("stat counts: 1 pending / 3 approved / 1 blocked", document.getElementById("memStWait").textContent === "1" && document.getElementById("memStOk").textContent === "3" && document.getElementById("memStNo").textContent === "1", [document.getElementById("memStWait").textContent, document.getElementById("memStOk").textContent, document.getElementById("memStNo").textContent].join("/"));
    var rows = Array.prototype.slice.call(document.querySelectorAll("#memList .mem-row"));
    var rowTxt = rows.map(function(r){ return r.textContent; }).join(" | ");
    window.__check("rows list every member with name + email", rows.length === 5 && rowTxt.indexOf("Ma Ma") >= 0 && rowTxt.indexOf("mama78785612@gmail.com") >= 0 && rowTxt.indexOf("newbie@gmail.com") >= 0 && rowTxt.indexOf("Bad Guy") >= 0);
    var adminRows = rows.filter(function(r){ return r.querySelector(".mem-adm"); });
    window.__check("admin rows carry the Admin badge", adminRows.length === 2 && adminRows[0].textContent.indexOf("Admin") >= 0);
    var pills = rows.map(function(r){ return (r.querySelector(".mem-pill") || {}).textContent || ""; });
    window.__check("pills show approved / pending / blocked", pills.filter(function(x){ return x === "Approved"; }).length === 3 && pills.filter(function(x){ return x === "Pending"; }).length === 1 && pills.filter(function(x){ return x === "Blocked"; }).length === 1, pills.join(","));
    var maRow = rows.filter(function(r){ return r.textContent.indexOf("mama78785612@gmail.com") >= 0; })[0];
    maRow.querySelector('button[data-act="block"]').click();
    await __wait(function(){ return document.getElementById("memStNo").textContent === "2"; }, 6000);
    var pb = window.__AUTH_LOG__.filter(function(x){ return x.method === "PATCH" && x.url.indexOf("mama78785612%40gmail.com") >= 0 && x.url.indexOf("updateMask.fieldPaths=status") >= 0; });
    window.__check("block sends PATCH updateMask=status blocked", pb.length >= 1 && JSON.parse(pb[0].body).fields.status.stringValue === "blocked" && M.docs["mama78785612@gmail.com"].status === "blocked", pb.length ? pb[0].body : "no patch");
    window.__check("counts update after blocking (2 approved / 2 blocked)", document.getElementById("memStOk").textContent === "2" && document.getElementById("memStNo").textContent === "2");
    var badRow = Array.prototype.slice.call(document.querySelectorAll("#memList .mem-row")).filter(function(r){ return r.textContent.indexOf("bad@gmail.com") >= 0; })[0];
    badRow.querySelector('button[data-act="approve"]').click();
    await __wait(function(){ return document.getElementById("memStOk").textContent === "3"; }, 6000);
    window.__check("approve sets status approved", M.docs["bad@gmail.com"].status === "approved" && document.getElementById("memStNo").textContent === "1");
    var beforePatch = window.__AUTH_LOG__.filter(function(x){ return x.method === "PATCH"; }).length;
    document.getElementById("memAddInput").value = "not-an-email";
    document.getElementById("btnMemAdd").click();
    await sleep(60);
    var afterPatch = window.__AUTH_LOG__.filter(function(x){ return x.method === "PATCH"; }).length;
    window.__check("invalid Gmail is rejected locally", document.getElementById("memMsg").textContent.indexOf("Enter a valid Gmail address") >= 0 && document.getElementById("memMsg").className.indexOf("err") >= 0 && afterPatch === beforePatch);
    document.getElementById("memAddInput").value = "Friend@Gmail.com";
    document.getElementById("btnMemAdd").click();
    await __wait(function(){ return document.getElementById("memMsg").textContent.indexOf("friend@gmail.com") >= 0 && document.querySelectorAll("#memList .mem-row").length === 6; }, 6000);
    var pa = window.__AUTH_LOG__.filter(function(x){ return x.method === "PATCH" && x.url.indexOf("friend%40gmail.com") >= 0; })[0];
    var paBody = pa ? JSON.parse(pa.body) : {};
    window.__check("add member creates an approved member doc", !!pa && pa.url.indexOf("updateMask.fieldPaths=status") >= 0 && pa.url.indexOf("updateMask.fieldPaths=role") >= 0 && pa.url.indexOf("updateMask.fieldPaths=createdAt") >= 0 && pa.url.indexOf("updateMask.fieldPaths=addedBy") >= 0 && paBody.fields.status.stringValue === "approved" && paBody.fields.role.stringValue === "member" && paBody.fields.email.stringValue === "friend@gmail.com" && paBody.fields.addedBy.stringValue === "moehtetthar.tky@gmail.com" && M.docs["friend@gmail.com"].status === "approved");
    window.__check("add clears the input and shows a confirmation", document.getElementById("memAddInput").value === "" && document.getElementById("memMsg").className.indexOf("err") < 0);
    document.getElementById("memAddInput").value = "newbie@gmail.com";
    document.getElementById("btnMemAdd").click();
    await __wait(function(){ return M.docs["newbie@gmail.com"].status === "approved" && document.getElementById("memStWait").textContent === "0"; }, 6000);
    var pe = window.__AUTH_LOG__.filter(function(x){ return x.method === "PATCH" && x.url.indexOf("newbie%40gmail.com") >= 0 && x.url.indexOf("updateMask.fieldPaths=status") >= 0; });
    window.__check("existing member is approved without resetting their fields", pe.length >= 1 && pe[pe.length-1].url.indexOf("updateMask.fieldPaths=name") < 0 && M.docs["newbie@gmail.com"].role === "member");
    document.querySelector('.wrap .lang-switch button[data-lang="my"]').click();
    await sleep(100);
    window.__check("Burmese panel strings", document.getElementById("memTitleEl").textContent === "Member စီမံခန့်ခွဲမှု" && document.querySelector('#memList button[data-act="approve"]').textContent === "ခွင့်ပြုမည်" && document.querySelector('#memList button[data-act="block"]').textContent === "ပိတ်မည်" && document.getElementById("btnMembers").textContent === "Member စီမံခန့်ခွဲမှု" && document.getElementById("btnSignOut").textContent === "ထွက်ရန်", document.getElementById("memTitleEl").textContent);
    window.__check("Burmese stat + pill labels", document.getElementById("memStOk").parentNode.textContent.indexOf("ခွင့်ပြုပြီး") >= 0 && document.getElementById("memList").textContent.indexOf("ခွင့်ပြုပြီး") >= 0);
    document.getElementById("btnMemClose").click();
    window.__check("Close hides the members modal", document.getElementById("memModal").classList.contains("hidden"));
    document.getElementById("btnMembers").click();
    await __wait(function(){ return !document.getElementById("memModal").classList.contains("hidden") && document.querySelectorAll("#memList .mem-row").length >= 6; }, 6000);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    window.__check("Esc closes the modal", document.getElementById("memModal").classList.contains("hidden"));
  }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
  window.__finish();
})();
""")

SCENARIOS["auth_signout"] = (SEED_AUTH_SIGNOUT, r"""
if(sessionStorage.getItem("__auth_so") === "1"){
  (async function(){
    try{
      await __wait(function(){ return !document.getElementById("btnGoogle").disabled && document.getElementById("authGate").style.display !== "none"; }, 8000);
      window.__check("after sign out: app locked again, login gate shown", document.documentElement.classList.contains("auth-locked") && !document.getElementById("authGate").classList.contains("hidden") && getComputedStyle(document.querySelector(".wrap")).display === "none");
      window.__check("session removed from localStorage", localStorage.getItem("arrpay2.auth.v1") === null);
      window.__check("account chip hidden", document.getElementById("acctRow").style.display === "none");
      sessionStorage.removeItem("__auth_so");
    }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
    window.__finish();
  })();
} else {
  (async function(){
    try{
      await __wait(function(){ return !document.documentElement.classList.contains("auth-locked"); }, 8000);
      sessionStorage.setItem("__auth_so", "1");
      document.getElementById("btnSignOut").click();
    }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); window.__finish(); }
  })();
}
""")

SCENARIOS["auth_direct"] = (SEED_AUTH_DIRECT, r"""
if(sessionStorage.getItem("__auth_dir") === "1"){
  (async function(){
    try{
      try{ window.__results = JSON.parse(sessionStorage.getItem("__auth_dir_res") || "[]"); }catch(e){}
      await __wait(function(){ return document.getElementById("btnGoogle") && !document.getElementById("btnGoogle").disabled && document.getElementById("authGate").style.display !== "none"; }, 8000);
      window.__FB_NEXT_ERR__ = { code: "auth/popup-closed-by-user", message: "Popup closed" };
      document.getElementById("btnGoogle").click();
      await __wait(function(){ return window.__FB_CALLS__.popup === 1 && !document.getElementById("btnGoogle").disabled && document.getElementById("authGate").style.display !== "none"; }, 6000);
      await sleep(120);
      window.__check("popup closed by user: no broker fallback, login screen, no error text", window.__OPEN_LOG__.length === 0 && document.getElementById("agMsg").textContent === "" && document.getElementById("btnGoogle").querySelector("span").textContent === "Sign in with Google", "open=" + window.__OPEN_LOG__.length + " msg=" + document.getElementById("agMsg").textContent);
      window.__FB_NEXT_ERR__ = { code: "auth/unauthorized-domain", message: "This domain is not authorized" };
      document.getElementById("btnGoogle").click();
      await __wait(function(){ return window.__OPEN_LOG__.length === 1; }, 6000);
      window.__check("unauthorized-domain falls back to the broker popup", window.__FB_CALLS__.popup === 2 && window.__OPEN_LOG__[0].indexOf("https://a365qr.pages.dev/broker.html?origin=") === 0 && window.__OPEN_LOG__[0].indexOf(encodeURIComponent(location.origin)) > 0, window.__OPEN_LOG__[0] || "none");
      window.dispatchEvent(new MessageEvent("message", { origin: "https://a365qr.pages.dev", data: { type: "arrpay2-auth", idToken: __authJwt("moehtetthar30@gmail.com"), refreshToken: "rt-broker", uid: "u-admin2", email: "moehtetthar30@gmail.com", name: "Admin Two", photo: "" } }));
      await __wait(function(){ return !document.documentElement.classList.contains("auth-locked"); }, 8000);
      var s = JSON.parse(localStorage.getItem("arrpay2.auth.v1") || "{}");
      window.__check("broker token unlocks and is stored", s.refreshToken === "rt-broker" && s.email === "moehtetthar30@gmail.com" && document.getElementById("acctMail").textContent === "moehtetthar30@gmail.com" && document.getElementById("acctAdmin").style.display !== "none");
      sessionStorage.removeItem("__auth_dir");
    }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
    window.__finish();
  })();
} else {
  (async function(){
    try{
      await __wait(function(){ return document.getElementById("btnGoogle") && !document.getElementById("btnGoogle").disabled && document.getElementById("authGate").style.display !== "none"; }, 8000);
      window.__FB_NEXT_USER__ = { uid: "u-tky", email: "moehtetthar.tky@gmail.com", displayName: "Mg Moe Htet Thar", photoURL: "", refreshToken: "rt-direct", getIdToken: function(){ return Promise.resolve(__authJwt("moehtetthar.tky@gmail.com")); } };
      document.getElementById("btnGoogle").click();
      await __wait(function(){ return !document.documentElement.classList.contains("auth-locked"); }, 8000);
      var c = window.__FB_CALLS__;
      window.__check("direct SDK sign-in: secondary app geoDirect + Google popup provider", c.apps.length >= 1 && c.apps[0].name === "geoDirect" && c.apps[0].authDomain === "a365-qr.firebaseapp.com" && c.apps[0].projectId === "a365-qr" && c.popup === 1 && c.providerParams && c.providerParams.prompt === "select_account", JSON.stringify(c.apps));
      window.__check("SDK persistence NONE + SDK signed out after reading tokens", c.persistence === "none" && c.signOut === 1);
      var s = JSON.parse(localStorage.getItem("arrpay2.auth.v1") || "{}");
      window.__check("direct sign-in unlocks + stores tokens (no broker popup)", s.refreshToken === "rt-direct" && s.email === "moehtetthar.tky@gmail.com" && window.__OPEN_LOG__.length === 0 && document.getElementById("acctMail").textContent === "moehtetthar.tky@gmail.com" && document.getElementById("acctAdmin").style.display !== "none");
      sessionStorage.setItem("__auth_dir", "1");
      sessionStorage.setItem("__auth_dir_res", JSON.stringify(window.__results));
      localStorage.removeItem("arrpay2.auth.v1");
      location.reload();
    }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); window.__finish(); }
  })();
}
""")

SCENARIOS["auth_lines"] = (SEED_AUTH_LINES, r"""
window.__ln = function(el){
  if(!el) return null;
  var r = document.createRange(); r.selectNodeContents(el);
  var list = Array.prototype.slice.call(r.getClientRects()).filter(function(x){ return x.width > 1 && x.height > 1; });
  var lines = [];
  list.forEach(function(x){
    var last = lines[lines.length-1];
    if(last && Math.abs((last.top + last.bottom)/2 - (x.top + x.bottom)/2) <= 3){
      last.left = Math.min(last.left, x.left); last.right = Math.max(last.right, x.right); last.top = Math.min(last.top, x.top); last.bottom = Math.max(last.bottom, x.bottom);
    } else lines.push({ top:x.top, bottom:x.bottom, left:x.left, right:x.right });
  });
  var cs = getComputedStyle(el);
  return { text: el.textContent, explicit: el.textContent.split("\n").length, visual: lines.length, overflow: el.scrollWidth > el.clientWidth + 1, ws: cs.whiteSpace, maxW: Math.round(Math.max.apply(null, lines.map(function(l){ return l.right - l.left; }))), boxW: el.clientWidth };
};
window.__lnOk = function(el, n){
  var m = window.__ln(el);
  return { ok: !!m && m.explicit === n && m.visual === n && !m.overflow && m.ws === "pre-line", detail: JSON.stringify(m) };
};
if(sessionStorage.getItem("__auth_lines") === "1"){
  (async function(){
    try{
      try{ window.__results = JSON.parse(sessionStorage.getItem("__auth_lines_res") || "[]"); }catch(e){}
      await __wait(function(){ return !document.documentElement.classList.contains("auth-locked"); }, 8000);
      document.getElementById("btnMembers").click();
      await __wait(function(){ return document.querySelectorAll("#memList .mem-row").length >= 2; }, 8000);
      document.querySelector('.wrap .lang-switch button[data-lang="my"]').click();
      await sleep(150);
      var g = window.__lnOk(document.querySelector(".mem-head p"), 2);
      window.__check("my member panel subtitle: 2 explicit lines = 2 visual lines, pre-line, no wrap", g.ok, g.detail);
      var h = window.__lnOk(document.querySelector(".mem-note"), 2);
      window.__check("my member panel note: 2 explicit lines = 2 visual lines, pre-line, no wrap", h.ok, h.detail);
      document.querySelector('.wrap .lang-switch button[data-lang="en"]').click();
      await sleep(150);
      var i1 = window.__lnOk(document.querySelector(".mem-head p"), 2), i2 = window.__lnOk(document.querySelector(".mem-note"), 2);
      window.__check("en member panel subtitle + note: 2 lines each, no wrap", i1.ok && i2.ok, i1.detail + " | " + i2.detail);
      document.getElementById("btnMemClose").click();
      sessionStorage.removeItem("__auth_lines"); sessionStorage.removeItem("__auth_lines_res");
    }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); }
    window.__finish();
  })();
} else {
  (async function(){
    try{
      await __wait(function(){ return document.getElementById("btnGoogle") && !document.getElementById("btnGoogle").disabled && document.getElementById("authGate").style.display !== "none"; }, 8000);
      document.querySelector('#authGate .lang-switch button[data-lang="my"]').click();
      await sleep(120);
      var a = window.__lnOk(document.getElementById("agTitle"), 2);
      window.__check("my gate title: 2 explicit lines = 2 visual lines, pre-line, no wrap", a.ok, a.detail);
      var b = window.__lnOk(document.querySelector(".ag-sub"), 2);
      window.__check("my gate subtitle: 2 lines, no wrap", b.ok, b.detail);
      var c = window.__lnOk(document.querySelector(".ag-foot"), 2);
      window.__check("my gate footnote: 2 lines, no wrap", c.ok, c.detail);
      document.querySelector('#authGate .lang-switch button[data-lang="en"]').click();
      await sleep(120);
      var d1 = window.__lnOk(document.querySelector(".ag-sub"), 2), d2 = window.__lnOk(document.querySelector(".ag-foot"), 2);
      window.__check("en gate subtitle + footnote: 2 lines each, no wrap", d1.ok && d2.ok, d1.detail + " | " + d2.detail);
      window.__AUTH_NEXT = { idToken: __authJwt("waiting@gmail.com"), refreshToken: "rt-w", uid: "u-w", email: "waiting@gmail.com", name: "Wait Ing", photo: "" };
      document.getElementById("btnGoogle").click();
      await __wait(function(){ return document.getElementById("agStateTitle").textContent.indexOf("Waiting for approval") >= 0; }, 8000);
      document.querySelector('#authGate .lang-switch button[data-lang="my"]').click();
      await sleep(120);
      var e = window.__lnOk(document.getElementById("agStateBody"), 2);
      window.__check("my pending screen body: 2 lines, no wrap", e.ok, e.detail);
      M.docs["waiting@gmail.com"].status = "blocked";
      await __wait(function(){ return document.getElementById("agPill").textContent.indexOf("ပိတ်ထား") >= 0; }, 14000);
      var f = window.__lnOk(document.getElementById("agStateBody"), 2);
      window.__check("my blocked screen body: 2 lines, no wrap", f.ok, f.detail);
      sessionStorage.setItem("__auth_lines", "1");
      sessionStorage.setItem("__auth_lines_res", JSON.stringify(window.__results));
      localStorage.removeItem("arrpay2.auth.v1");
      location.reload();
    }catch(e){ window.__check("scenario exception", false, (e && e.stack) || e); window.__finish(); }
  })();
}
""")

class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def build_page(app_html, seed, scenario_js):
    page = app_html
    # seed localStorage right after <body> so it runs before the app script
    m = re.search(r"<body[^>]*>", page)
    if not m:
        raise RuntimeError("no <body> tag")
    seed_tag = "\n<script>" + seed + "</script>\n"
    page = page[:m.end()] + seed_tag + page[m.end():]
    idx = page.rfind("</body>")
    if idx < 0:
        raise RuntimeError("no </body>")
    inject = SHARED_JS + "\n<script>\n" + scenario_js + "\n</script>\n"
    return page[:idx] + inject + page[idx:]


def run_scenario(name, html_path, workdir):
    seed, js = SCENARIOS[name]
    # R30: every legacy scenario bypasses the Firebase sign-in gate; auth_* scenarios exercise it.
    if not name.startswith("auth_"):
        seed = "window.__GEO_AUTH_OFF__=true;\n" + seed
    app_html = open(html_path, encoding="utf-8").read()
    page = build_page(app_html, seed, js)
    out_file = os.path.join(workdir, name + ".html")
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(page)
    profile = os.path.join(workdir, "profile_" + name)
    cmd = [CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", "--disable-extensions",
           "--user-data-dir=" + profile, "--virtual-time-budget=25000", "--dump-dom",
           "http://127.0.0.1:%d/%s.html" % (PORT, name)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return [{"name": "chrome timeout", "ok": False, "detail": ""}], ["chrome timed out"]
    dom = r.stdout
    m = re.search(r'<div id="TAG">(.*?)</div>', dom, re.S)
    if not m:
        tail = (r.stderr or "")[-400:]
        return [{"name": "no results tag", "ok": False, "detail": tail}], []
    data = json.loads(html_mod.unescape(m.group(1)))
    return data.get("results", []), data.get("jserr", [])


PORT = 0


def main():
    global PORT
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=None)
    ap.add_argument("--only", default=None)
    args = ap.parse_args()
    html_path = args.app or os.path.join(ROOT, "index.html")
    if not os.path.exists(html_path):
        html_path = os.path.join(ROOT, "geoscope.html")
    if not os.path.exists(CHROME):
        print("Chrome not found at", CHROME)
        return 2

    workdir = tempfile.mkdtemp(prefix="arrpay2_tests_")
    handler = partial(QuietHandler, directory=workdir)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    PORT = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    names = [args.only] if args.only else list(SCENARIOS.keys())
    total_ok = 0
    total_fail = 0
    failed_scenarios = []
    try:
        for name in names:
            if name not in SCENARIOS:
                print("unknown scenario:", name)
                continue
            results, jserr = run_scenario(name, html_path, workdir)
            fails = [x for x in results if not x["ok"]]
            if jserr:
                fails.append({"name": "JS errors", "ok": False, "detail": "; ".join(jserr[:3])})
            if not results:
                fails.append({"name": "no checks ran", "ok": False, "detail": ""})
            total_ok += len([x for x in results if x["ok"]])
            total_fail += len(fails)
            status = "PASS" if not fails else "FAIL"
            print("[%s] %s (%d checks)" % (status, name, len(results)))
            for x in fails:
                print("    x %s — %s" % (x["name"], x["detail"]))
            if fails:
                failed_scenarios.append(name)
    finally:
        srv.shutdown()
        shutil.rmtree(workdir, ignore_errors=True)

    print("-" * 60)
    print("checks: %d passed, %d failed; scenarios failed: %s" % (total_ok, total_fail, ", ".join(failed_scenarios) or "none"))
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
