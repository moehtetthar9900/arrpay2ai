// Arrpay2 Ai — same-origin proxy for AI providers that block browser CORS,
// plus /api/geo lookups (reverse geocode, place search, nearby Wikipedia,
// nearby named OpenStreetMap features) so the analyst AI can be cross-checked
// against map data and the web. Nothing is logged or stored.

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

const GEO_UA = "Arrpay2Ai-GeoCheck/1.0 (https://www.moehtetthar.cv)";
const NOMINATIM = "https://nominatim.openstreetmap.org";
const OVERPASS = [
  "https://overpass-api.de/api/interpreter",
  "https://overpass.kumi.systems/api/interpreter",
  "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
  "https://overpass.private.coffee/api/interpreter"
];

function jsonErr(message, status) {
  return new Response(JSON.stringify({ error: { message: message, type: "proxy_error" } }), {
    status: status || 502,
    headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }
  });
}

function geoOut(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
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

function requestAllowed(request) {
  const origin = request.headers.get("Origin") || "";
  if (originAllowed(origin)) return true;
  if (!origin) {
    // Same-origin GET fetches usually carry only Referer (no Origin).
    try {
      const ref = request.headers.get("Referer") || "";
      if (ref) return originAllowed(new URL(ref).origin);
    } catch (e) { return false; }
  }
  return false;
}

function hostAllowed(host) {
  if (ALLOWED_HOSTS.indexOf(host) >= 0) return true;
  return ALLOWED_SUFFIXES.some(function (s) { return host.endsWith(s); });
}

async function fetchT(url, opts, ms) {
  const ctrl = new AbortController();
  const timer = setTimeout(function () { ctrl.abort(); }, ms || 12000);
  try {
    return await fetch(url, Object.assign({}, opts || {}, { signal: ctrl.signal }));
  } finally {
    clearTimeout(timer);
  }
}

function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371, rad = Math.PI / 180;
  const dLat = (lat2 - lat1) * rad, dLon = (lon2 - lon1) * rad;
  const a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function normNominatimItem(d) {
  return {
    name: d.name || String(d.display_name || "").split(",")[0] || "",
    displayName: d.display_name || "",
    category: d.category || d.class || "",
    type: d.type || "",
    lat: parseFloat(d.lat), lon: parseFloat(d.lon)
  };
}

async function geoReverse(lat, lon) {
  const u = NOMINATIM + "/reverse?format=jsonv2&zoom=18&addressdetails=1&accept-language=my,en&lat=" +
    encodeURIComponent(lat) + "&lon=" + encodeURIComponent(lon);
  const r = await fetchT(u, { headers: { "User-Agent": GEO_UA, "Accept": "application/json", "Accept-Language": "my,en;q=0.8" } }, 12000);
  if (!r.ok) return geoOut({ error: "nominatim " + r.status, displayName: "", address: {} }, 200);
  const d = await r.json();
  const a = d.address || {};
  return geoOut({
    displayName: d.display_name || "",
    name: d.name || "",
    category: d.category || "",
    type: d.type || "",
    lat: d.lat, lon: d.lon,
    address: {
      village: a.village || a.hamlet || a.neighbourhood || a.suburb || "",
      town: a.town || "", city: a.city || "", county: a.county || "", state: a.state || "",
      postcode: a.postcode || "", country: a.country || "", countryCode: a.country_code || ""
    }
  });
}

async function geoSearch(q, lat, lon) {
  let u = NOMINATIM + "/search?format=jsonv2&limit=5&addressdetails=1&accept-language=my,en&q=" + encodeURIComponent(q);
  if (isFinite(lat) && isFinite(lon)) {
    const d = 1.5;
    u += "&viewbox=" + (lon - d) + "," + (lat + d) + "," + (lon + d) + "," + (lat - d) + "&bounded=0";
  }
  const r = await fetchT(u, { headers: { "User-Agent": GEO_UA, "Accept": "application/json", "Accept-Language": "my,en;q=0.8" } }, 12000);
  if (!r.ok) return geoOut({ items: [], error: "nominatim " + r.status }, 200);
  const arr = await r.json();
  const items = (Array.isArray(arr) ? arr : []).map(normNominatimItem).filter(function (x) { return isFinite(x.lat) && isFinite(x.lon); });
  return geoOut({ items: items });
}

async function geoWiki(lat, lon, radius) {
  const out = [];
  const langs = ["en", "my"];
  for (let li = 0; li < langs.length; li++) {
    const lang = langs[li];
    try {
      const gs = "https://" + lang + ".wikipedia.org/w/api.php?action=query&list=geosearch&gscoord=" +
        lat + "%7C" + lon + "&gsradius=" + radius + "&gslimit=6&format=json&origin=*";
      const r = await fetchT(gs, { headers: { "User-Agent": GEO_UA, "Accept": "application/json" } }, 9000);
      if (!r.ok) continue;
      const d = await r.json();
      const arr = (d && d.query && d.query.geosearch) || [];
      if (!arr.length) continue;
      const picked = arr.slice(0, 4);
      const titles = picked.map(function (x) { return x.title; }).join("|");
      let pages = {};
      try {
        const ex = "https://" + lang + ".wikipedia.org/w/api.php?action=query&prop=extracts&exintro=1&explaintext=1&exchars=420&titles=" +
          encodeURIComponent(titles) + "&format=json&origin=*";
        const r2 = await fetchT(ex, { headers: { "User-Agent": GEO_UA, "Accept": "application/json" } }, 9000);
        if (r2.ok) { const d2 = await r2.json(); pages = (d2 && d2.query && d2.query.pages) || {}; }
      } catch (e) { pages = {}; }
      const byTitle = {};
      Object.keys(pages).forEach(function (k) { byTitle[pages[k].title] = pages[k]; });
      picked.forEach(function (x) {
        const p = byTitle[x.title] || {};
        out.push({
          title: x.title, lang: lang, distM: Math.round(x.dist),
          extract: String(p.extract || "").replace(/\s+/g, " ").trim().slice(0, 380),
          url: "https://" + lang + ".wikipedia.org/wiki/" + encodeURIComponent(String(x.title).replace(/ /g, "_"))
        });
      });
    } catch (e) { /* try the next language */ }
  }
  out.sort(function (a, b) { return a.distM - b.distM; });
  return geoOut({ items: out.slice(0, 6) });
}

async function geoPoi(lat, lon, radius) {
  const q = "[out:json][timeout:8];(nwr(around:" + radius + "," + lat + "," + lon + ")[\"name\"];);out center tags 80;";
  for (let i = 0; i < OVERPASS.length; i++) {
    const ep = OVERPASS[i];
    try {
      const r = await fetchT(ep, {
        method: "POST",
        headers: { "User-Agent": GEO_UA, "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json" },
        body: "data=" + encodeURIComponent(q)
      }, 9000);
      if (!r.ok) continue;
      const txt = await r.text();
      let d;
      try { d = JSON.parse(txt); } catch (e) { continue; }
      if (!d || !Array.isArray(d.elements)) continue;
      const items = [];
      for (let k = 0; k < d.elements.length; k++) {
        const el = d.elements[k];
        const t = el.tags || {};
        const name = t.name || t["name:en"] || t["name:my"] || "";
        if (!name) continue;
        const la = el.lat != null ? el.lat : (el.center && el.center.lat);
        const lo = el.lon != null ? el.lon : (el.center && el.center.lon);
        if (la == null || lo == null) continue;
        const cat = t.shop || t.tourism || t.amenity || t.landuse || t.leisure || t.place || t.natural || t.highway || t.man_made || t.historic || t.office || t.craft || t.waterway || "";
        items.push({
          name: name, nameEn: t["name:en"] || "", category: cat,
          distM: Math.round(haversineKm(lat, lon, la, lo) * 1000),
          lat: Number(Number(la).toFixed(6)), lon: Number(Number(lo).toFixed(6))
        });
      }
      items.sort(function (a, b) { return a.distM - b.distM; });
      const seen = {}, uniq = [];
      for (let k = 0; k < items.length && uniq.length < 35; k++) {
        const key = items[k].name.toLowerCase();
        if (seen[key]) continue;
        seen[key] = 1;
        uniq.push(items[k]);
      }
      if (uniq.length) return geoOut({ items: uniq, source: ep });
    } catch (e) { /* try the next endpoint */ }
  }
  return geoOut({ items: [], error: "overpass_unavailable" });
}

async function handleGeo(url, request) {
  if (request.method === "OPTIONS") return new Response(null, { status: 204 });
  if (request.method !== "GET") return jsonErr("Method not allowed", 405);
  if (!requestAllowed(request)) return jsonErr("Origin not allowed", 403);
  const type = url.searchParams.get("type") || "";
  const lat = parseFloat(url.searchParams.get("lat") || "");
  const lon = parseFloat(url.searchParams.get("lon") || "");
  const clampR = function (v, lo, hi, def) {
    const n = parseFloat(v);
    if (!isFinite(n)) return def;
    return Math.max(lo, Math.min(hi, Math.round(n)));
  };
  try {
    if (type === "reverse") {
      if (!isFinite(lat) || !isFinite(lon)) return jsonErr("lat/lon required", 400);
      return await geoReverse(lat, lon);
    }
    if (type === "search") {
      const q = (url.searchParams.get("q") || "").trim();
      if (!q) return jsonErr("q required", 400);
      return await geoSearch(q, lat, lon);
    }
    if (type === "wiki") {
      if (!isFinite(lat) || !isFinite(lon)) return jsonErr("lat/lon required", 400);
      return await geoWiki(lat, lon, clampR(url.searchParams.get("r"), 500, 10000, 5000));
    }
    if (type === "poi") {
      if (!isFinite(lat) || !isFinite(lon)) return jsonErr("lat/lon required", 400);
      return await geoPoi(lat, lon, clampR(url.searchParams.get("r"), 200, 5000, 1500));
    }
    return jsonErr("Unknown type (use reverse | search | wiki | poi)", 400);
  } catch (e) {
    if (e && (e.name === "AbortError" || /abort/i.test(String(e.message)))) return jsonErr("Geo lookup timed out", 504);
    return jsonErr("Geo lookup failed: " + (e && e.message ? e.message : String(e)), 502);
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/api/geo") return handleGeo(url, request);
    if (url.pathname === "/api/proxy") {
      if (request.method === "OPTIONS") return new Response(null, { status: 204 });
      if (request.method !== "POST" && request.method !== "GET") return jsonErr("Method not allowed", 405);
      if (!requestAllowed(request)) return jsonErr("Origin not allowed", 403);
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
