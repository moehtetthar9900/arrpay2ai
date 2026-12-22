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
