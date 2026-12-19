// Arrpay2 Ai — same-origin proxy for AI providers that block browser CORS.
// Only forwards to an allowlist of AI API hosts, only for requests coming from this site's pages.
// Nothing is logged or stored.

const ALLOWED_HOSTS = [
  "api.xpiki.com", "api.aiplus.cyou",
  "api.openai.com", "api.anthropic.com", "api.deepseek.com", "openrouter.ai",
  "api.groq.com", "api.mistral.ai", "api.together.xyz", "api.fireworks.ai",
  "api.x.ai", "api.perplexity.ai", "api.moonshot.ai", "api.moonshot.cn",
  "api.siliconflow.cn", "api.cerebras.ai", "generativelanguage.googleapis.com",
  "aihubmix.com", "api.302.ai", "api.302ai.cn", "api.laozhang.ai", "api.gpt.ge",
  "api.oaipro.com", "api.chatanywhere.tech", "api.chatanywhere.com.cn",
  "api.xyhelper.com", "api.xty.app"
];
const ALLOWED_SUFFIXES = [".xpiki.com", ".aiplus.cyou", ".arrpay2ai.pages.dev"];
const ALLOWED_ORIGINS = ["https://www.moehtetthar.cv", "https://moehtetthar.cv", "https://arrpay2ai.pages.dev"];
const ALLOWED_ORIGIN_SUFFIXES = [".arrpay2ai.pages.dev"];

function jsonErr(message, status) {
  return new Response(JSON.stringify({ error: { message: message, type: "proxy_error" } }), {
    status: status || 502,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }
  });
}

function originAllowed(origin) {
  if (!origin) return false;
  if (ALLOWED_ORIGINS.indexOf(origin) >= 0) return true;
  try {
    const h = new URL(origin).hostname;
    return ALLOWED_ORIGIN_SUFFIXES.some(function (s) { return h.endsWith(s); });
  } catch (e) { return false; }
}

function hostAllowed(host) {
  if (ALLOWED_HOSTS.indexOf(host) >= 0) return true;
  return ALLOWED_SUFFIXES.some(function (s) { return host.endsWith(s); });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/proxy") {
      if (request.method === "OPTIONS") return new Response(null, { status: 204 });
      if (request.method !== "POST" && request.method !== "GET") return jsonErr("Method not allowed", 405);
      const origin = request.headers.get("Origin") || "";
      let okOrigin = originAllowed(origin);
      if (!okOrigin && !origin) {
        // Some browsers omit Origin on same-origin GET/POST — fall back to Referer.
        try {
          const ref = request.headers.get("Referer") || "";
          if (ref) okOrigin = originAllowed(new URL(ref).origin);
        } catch (e) { okOrigin = false; }
      }
      if (!okOrigin) return jsonErr("Origin not allowed", 403);
      const target = request.headers.get("x-upstream-url") || "";
      let tu;
      try { tu = new URL(target); } catch (e) { return jsonErr("Invalid upstream URL", 400); }
      if (tu.protocol !== "https:") return jsonErr("Only https upstreams are allowed", 400);
      if (!hostAllowed(tu.hostname)) return jsonErr("Host not allowed for proxy: " + tu.hostname, 403);
      let fwd = {};
      const enc = request.headers.get("x-upstream-headers") || "";
      if (enc) {
        try { fwd = JSON.parse(atob(enc)); } catch (e) { return jsonErr("Bad upstream headers", 400); }
      }
      const headers = new Headers();
      Object.keys(fwd).forEach(function (k) {
        if (typeof fwd[k] === "string" && !/^(host|cookie|origin|referer|content-length)$/i.test(k)) headers.set(k, fwd[k]);
      });
      const ctrl = new AbortController();
      const timer = setTimeout(function () { ctrl.abort(); }, 150000);
      try {
        const body = (request.method === "GET") ? undefined : await request.arrayBuffer();
        const resp = await fetch(tu.toString(), { method: request.method, headers: headers, body: body, redirect: "follow", signal: ctrl.signal });
        clearTimeout(timer);
        const out = new Headers();
        out.set("Content-Type", resp.headers.get("content-type") || "application/json; charset=utf-8");
        out.set("Cache-Control", "no-store");
        return new Response(resp.body, { status: resp.status, headers: out });
      } catch (e) {
        clearTimeout(timer);
        if (e && (e.name === "AbortError" || /abort/i.test(String(e && e.message)))) return jsonErr("Upstream timed out after 150s", 504);
        return jsonErr("Upstream request failed: " + (e && e.message ? e.message : String(e)), 502);
      }
    }
    return env.ASSETS.fetch(request);
  }
};
