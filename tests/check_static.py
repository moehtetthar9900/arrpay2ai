#!/usr/bin/env python3
"""Static checks for geoscope.html / index.html before every deploy.

1. JS syntax: extracts the largest <script> block and runs `node --check`.
2. i18n parity: DICT.en and DICT.my must have identical key sets and identical
   {placeholder} sets per key; every data-i18n / data-i18n-ph / data-tip key
   used in the HTML must exist in DICT.
3. Forbidden shadowing: no local `var t =` / `let t =` / `const t =` inside the
   main script (it would shadow the i18n t() helper).

Usage: python3 tests/check_static.py [path/to/index.html]
Exit code 0 = all checks pass.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_HTML = os.path.join(ROOT, "index.html")


def main():
    html_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_HTML
    if not os.path.exists(html_path):
        alt = os.path.join(ROOT, "geoscope.html")
        if os.path.exists(alt):
            html_path = alt
        else:
            print("not found:", html_path)
            return 2
    src = open(html_path, encoding="utf-8").read()
    ok = True

    # ---- 1. JS syntax ----
    scripts = re.findall(r"<script(?:\s[^>]*)?>([\s\S]*?)</script>", src)
    main_js = max(scripts, key=len)
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(main_js)
        tmp = f.name
    r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
    os.unlink(tmp)
    if r.returncode != 0:
        ok = False
        print("FAIL js syntax:", r.stderr.strip()[:800])
    else:
        print("ok   js syntax")

    # ---- 2. i18n parity ----
    m = re.search(r"var DICT = \{\s*en:\s*\{([\s\S]*?)\n\s*\},\s*my:\s*\{([\s\S]*?)\n\s*\}\s*\};", main_js)
    if not m:
        print("FAIL could not locate DICT block")
        return 1
    en_block, my_block = m.group(1), m.group(2)

    def keys_of(block):
        return dict(re.findall(r"([A-Za-z0-9_]+)\s*:\s*\"((?:[^\"\\]|\\.)*)\"", block))

    en, my = keys_of(en_block), keys_of(my_block)
    only_en = sorted(set(en) - set(my))
    only_my = sorted(set(my) - set(en))
    if only_en or only_my:
        ok = False
        print("FAIL i18n key parity: only-en=%s only-my=%s" % (only_en, only_my))
    else:
        print("ok   i18n keys: %d each" % len(en))

    ph = re.compile(r"\{([A-Za-z0-9_]+)\}")
    bad_ph = []
    for k in sorted(set(en) & set(my)):
        if set(ph.findall(en[k])) != set(ph.findall(my[k])):
            bad_ph.append(k)
    if bad_ph:
        ok = False
        print("FAIL placeholder parity:", bad_ph)
    else:
        print("ok   placeholder parity")

    used = set(re.findall(r'data-i18n="([^"]+)"', src))
    used |= set(re.findall(r'data-i18n-ph="([^"]+)"', src))
    used |= set(re.findall(r'data-tip="([^"]+)"', src))
    missing = sorted(k for k in used if k not in en)
    if missing:
        ok = False
        print("FAIL keys used in HTML but missing in DICT:", missing)
    else:
        print("ok   html data-i18n keys (%d referenced)" % len(used))

    # ---- 3. `t` shadowing ----
    shadows = re.findall(r"\b(?:var|let|const)\s+t\s*=", main_js)
    if shadows:
        ok = False
        print("FAIL local variable named t shadows i18n t(): %d occurrence(s)" % len(shadows))
    else:
        print("ok   no `t` shadowing")

    # ---- 4. worker (/api/geo + /api/proxy) ----
    worker = os.path.join(os.path.dirname(os.path.abspath(html_path)), "_worker.js")
    if not os.path.exists(worker):
        worker = os.path.join(ROOT, "site", "_worker.js")
    if os.path.exists(worker):
        wsrc = open(worker, encoding="utf-8").read()
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
            f.write(wsrc)
            wtmp = f.name
        r = subprocess.run(["node", "--check", wtmp], capture_output=True, text=True)
        os.unlink(wtmp)
        if r.returncode != 0:
            ok = False
            print("FAIL worker js syntax:", r.stderr.strip()[:600])
        else:
            print("ok   worker js syntax")
        need = ["/api/geo", "/api/proxy", 'type === "reverse"', 'type === "search"', 'type === "wiki"', 'type === "poi"',
                "nominatim.openstreetmap.org", "wikipedia.org", "overpass", "Origin not allowed", "User-Agent"]
        miss = [n for n in need if n not in wsrc]
        if miss:
            ok = False
            print("FAIL worker missing:", miss)
        else:
            print("ok   worker geo endpoints + allowlist checks")
        if "ALLOWED_HOSTS" in wsrc and "hostAllowed" in wsrc:
            print("ok   worker proxy host allowlist present")
        else:
            ok = False
            print("FAIL worker proxy allowlist missing")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
