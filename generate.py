#!/usr/bin/env python3
"""Generates the animated commit-grid SVGs for the GitHub profile README.

Run locally:   python generate.py
In Actions:    GITHUB_TOKEN is picked up automatically (see .github/workflows).
Only the Python standard library is needed.
"""
import datetime as dt
import hashlib
import html
import json
import math
import os
import random
import re
import textwrap
import urllib.request

USER = os.environ.get("GH_USER", "fuzailfaraz")
TOKEN = os.environ.get("GITHUB_TOKEN")
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets")
CACHE = os.path.join(OUT, "data.json")
os.makedirs(OUT, exist_ok=True)

BG, BORDER, PANEL = "#07110a", "#14331f", "#050d08"
LV = ["#12281a", "#0e4a23", "#1a7f37", "#2ea043", "#4ade80"]
TXT, DIM, ACC = "#d7f5e0", "#6f9580", "#7ee787"

# ----------------------------------------------------------------- data ---


def http(url, api=False):
    h = {"User-Agent": "profile-readme-generator"}
    if api:
        h["Accept"] = "application/vnd.github+json"
        if TOKEN:
            h["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
        return r.read().decode("utf8", "replace")


def fetch_contributions():
    page = http(f"https://github.com/users/{USER}/contributions")
    counts = {}
    for m in re.finditer(r'for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]*)<', page):
        n = re.match(r"\s*(\d+)\s+contribution", m.group(2))
        counts[m.group(1)] = int(n.group(1)) if n else 0
    cells = []
    for tag in re.findall(r"<td[^>]*ContributionCalendar-day[^>]*>", page):
        d = re.search(r'data-date="([\d-]+)"', tag)
        i = re.search(r'id="([^"]+)"', tag)
        lv = re.search(r'data-level="(\d)"', tag)
        if d and lv:
            cells.append({"date": d.group(1), "level": int(lv.group(1)),
                          "count": counts.get(i.group(1) if i else "", 0)})
    if len(cells) < 300:
        raise RuntimeError("contribution calendar not found")
    cells.sort(key=lambda c: c["date"])
    return cells


def fetch_profile():
    repos = json.loads(http(f"https://api.github.com/users/{USER}/repos?per_page=100", api=True))
    langs = {}
    for r in repos:
        if r.get("language") and not r.get("fork"):
            langs[r["language"]] = langs.get(r["language"], 0) + 1
    stars = sum(r["stargazers_count"] for r in repos)

    def search(kind):
        q = f"https://api.github.com/search/issues?q=author:{USER}+type:{kind}&per_page=1"
        return json.loads(http(q, api=True))["total_count"]
    return {"repos": len(repos), "stars": stars, "langs": langs,
            "prs": search("pr"), "issues": search("issue")}


FALLBACK = {"repos": 13, "stars": 1, "prs": 0, "issues": 0,
            "langs": {"Python": 4, "C++": 3, "TypeScript": 2, "HTML": 2,
                      "JavaScript": 1, "Jupyter Notebook": 1}}


def load():
    cache = {}
    if os.path.exists(CACHE):
        cache = json.load(open(CACHE))
    try:
        cells = fetch_contributions()
    except Exception as e:  # keep the last good data
        print("contributions:", e)
        cells = cache.get("cells")
        if not cells:
            raise
    try:
        prof = fetch_profile()
    except Exception as e:
        print("profile:", e)
        prof = cache.get("profile", FALLBACK)
    json.dump({"cells": cells, "profile": prof}, open(CACHE, "w"))
    return cells, prof


def streaks(cells):
    days = [(dt.date.fromisoformat(c["date"]), c["count"] > 0 or c["level"] > 0) for c in cells]
    best, cur, start = (0, None, None), 0, None
    for d, on in days:
        if on:
            if cur == 0:
                start = d
            cur += 1
            if cur > best[0]:
                best = (cur, start, d)
        else:
            cur = 0
    # current streak: today may still be empty, so allow one day of grace
    i = len(days) - 1
    if not days[i][1]:
        i -= 1
    n, end = 0, days[i][0] if i >= 0 else None
    while i >= 0 and days[i][1]:
        n += 1
        i -= 1
    cstart = end - dt.timedelta(days=n - 1) if n else None
    return {"best": best, "cur": (n, cstart, end), "last": days[-1][0]}


def fd(d):
    return f"{d.strftime('%b')} {d.day}, {d.year}"


# ------------------------------------------------------------- svg bits ---
BASE_CSS = """
text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace}
.pop{transform-box:fill-box;transform-origin:center;animation:pop .5s cubic-bezier(.3,1.7,.5,1) backwards}
@keyframes pop{from{transform:scale(0);opacity:0}}
.tw{animation:tw 4s ease-in-out infinite}
@keyframes tw{0%,100%{opacity:1}50%{opacity:.4}}
.fade{animation:fade .6s ease-out backwards}
@keyframes fade{from{opacity:0;transform:translateY(8px)}}
.blink{animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def svg(w, h, body, title, css=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{esc(title)}"><title>{esc(title)}</title>'
            f"<style>{BASE_CSS}{css}</style>{body}</svg>")


def card(x, y, w, h):
    return (f'<rect x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" rx="14" '
            f'fill="{BG}" stroke="{BORDER}"/>')


def cell(x, y, s, level, delay=0.0, tw=None, extra=""):
    r = (f'<rect class="pop" x="{x:.1f}" y="{y:.1f}" width="{s}" height="{s}" rx="2.2" '
         f'fill="{LV[level]}" style="animation-delay:{delay:.2f}s" {extra}/>')
    if tw is not None:
        r = f'<g class="tw" style="animation-delay:{tw:.2f}s">{r}</g>'
    return r


def title_bar(text, sub, x=24, y=34):
    icon = "".join(f'<rect x="{x + (i % 2) * 8}" y="{y - 11 + (i // 2) * 8}" width="6" height="6" rx="1.4" '
                   f'fill="{LV[[2, 4, 3, 1][i]]}"/>' for i in range(4))
    return (f'{icon}<text x="{x + 24}" y="{y}" font-size="15" font-weight="700" fill="{TXT}">{esc(text)}</text>'
            f'<text x="{x + 30 + len(text) * 9.2}" y="{y}" font-size="12" fill="{DIM}">{esc(sub)}</text>')


_clip = [0]


def typed(x, y, inner, nchars, begin, size, per_char=0.05, anchor_cursor=True):
    """Typewriter text. `inner` is tspans markup; nchars its visible length."""
    _clip[0] += 1
    cid = f"c{_clip[0]}"
    cw = size * 0.6
    vals = ";".join(f"{i * cw:.1f}" for i in range(nchars + 1))
    dur = nchars * per_char
    out = (f'<clipPath id="{cid}"><rect x="{x}" y="{y - size - 2}" width="0" height="{size + 10}">'
           f'<animate attributeName="width" values="{vals}" calcMode="discrete" dur="{dur:.2f}s" '
           f'begin="{begin}s" fill="freeze"/></rect></clipPath>'
           f'<text x="{x}" y="{y}" font-size="{size}" clip-path="url(#{cid})">{inner}</text>')
    if anchor_cursor:
        cx = x + nchars * cw + 2
        out += (f'<rect class="blink" x="{cx:.1f}" y="{y - size + 1}" width="{size * .5:.1f}" height="{size}" '
                f'fill="{ACC}" visibility="hidden"><set attributeName="visibility" to="visible" '
                f'begin="{begin + dur:.2f}s"/></rect>')
    return out


# ---------------------------------------------------------------- header --
GLYPHS = {
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
}


def header():
    W, H, p, s = 900, 300, 12, 10
    x0, y0, GC, GR = 30, 92, 70, 9
    name = "FUZAIL FARAZ"
    cols = []
    for i, ch in enumerate(name):
        if ch == " ":
            cols += [[0] * 7] * 3
            continue
        g = GLYPHS[ch]
        cols += [[int(g[r][c]) for r in range(7)] for c in range(5)]
        if i + 1 < len(name):
            cols.append([0] * 7)
    rng = random.Random(7)
    lit = {}
    for c, col in enumerate(cols):
        for r, v in enumerate(col):
            if v:
                lit[(c + 1, r + 1)] = rng.choice([2, 3, 3, 4, 4])
    b = [card(0, 0, W, H)]
    for i, col in enumerate(["#ff5f56", "#ffbd2e", "#27c93f"]):
        b.append(f'<circle cx="{34 + i * 18}" cy="26" r="5" fill="{col}" opacity=".85"/>')
    b.append(f'<text x="100" y="30" font-size="12" fill="{DIM}">zsh - ~/fuzailfaraz</text>')
    b.append(typed(30, 68, f'<tspan fill="{ACC}">~/fuzailfaraz</tspan><tspan fill="{DIM}"> $ whoami</tspan>',
                   22, 0.3, 14, 0.06))
    b.append(f'<defs><pattern id="g" width="{p}" height="{p}" patternUnits="userSpaceOnUse">'
             f'<rect width="{s}" height="{s}" rx="2.2" fill="{LV[0]}"/></pattern></defs>'
             f'<rect x="{x0}" y="{y0}" width="{GC * p}" height="{GR * p}" fill="url(#g)"/>')
    for (c, r), lvl in lit.items():
        b.append(cell(x0 + c * p, y0 + r * p, s, lvl, 1.0 + c * 0.03 + r * 0.01, tw=3 + c * 0.06))
    free = [(c, r) for c in range(GC) for r in range(GR) if (c, r) not in lit and (r in (0, 8) or c in (0, GC - 1))]
    for c, r in rng.sample(free, 34):
        b.append(cell(x0 + c * p, y0 + r * p, s, rng.choice([1, 1, 2, 3]), 2.6 + rng.random() * 1.5,
                      tw=rng.random() * 4))
    ly = y0 + GR * p + 14
    lx = x0 + GC * p - 128
    b.append(f'<text x="{lx - 34}" y="{ly + 9}" font-size="11" fill="{DIM}">Less</text>')
    for i in range(5):
        b.append(f'<rect x="{lx + i * 14}" y="{ly}" width="10" height="10" rx="2" fill="{LV[i]}"/>')
    b.append(f'<text x="{lx + 76}" y="{ly + 9}" font-size="11" fill="{DIM}">More</text>')
    b.append(typed(30, 252, f'<tspan fill="{TXT}" font-weight="700">Data Science student</tspan>'
                            f'<tspan fill="{ACC}"> · </tspan><tspan fill="{TXT}" font-weight="700">AI &amp; ML builder</tspan>',
                   38, 2.6, 22, 0.04))
    b.append(f'<text class="fade" style="animation-delay:4.4s" x="30" y="278" font-size="13" fill="{DIM}">'
             f'Pakistan  ·  <tspan fill="{ACC}">@{esc(USER)}</tspan></text>')
    return svg(W, H, "".join(b), "Fuzail Faraz, Data Science student")


# ----------------------------------------------------------------- about --
def about(total, st, langs):
    W, H = 900, 282
    top = ", ".join(l for l, _ in sorted(langs.items(), key=lambda kv: -kv[1])[:3])
    bd = st["best"]
    rows = [
        ("(HEAD -> main)", "Data Science student | Building AI for real local problems", "now"),
        (None, f"Writing {top}", str(st["last"].year)),
        (None, f"{total} contributions in the last year", "last 12 months"),
        (None, f"Longest streak: {bd[0]} days", str(bd[2].year) if bd[2] else ""),
    ]
    b = [card(0, 0, W, H), title_bar("About", "git log --graph")]
    b.append(f'<rect x="24" y="56" width="852" height="200" rx="10" fill="{PANEL}" stroke="{BORDER}"/>')
    b.append(f'<text x="44" y="86" font-size="13" fill="{DIM}">$ git log --graph --oneline --decorate</text>')
    y0, step = 122, 34
    b.append(f'<rect x="57" y="{y0}" width="2" height="0" fill="{LV[3]}">'
             f'<animate attributeName="height" from="0" to="{step * 3}" dur="1.4s" begin="0.4s" fill="freeze"/></rect>')
    for i, (tag, msg, when) in enumerate(rows):
        y = y0 + i * step
        d = 0.3 + i * 0.45
        h = hashlib.md5(msg.encode()).hexdigest()[:7]
        mx = 150
        parts = ""
        if tag:
            parts += f'<text x="150" y="{y + 5}" font-size="13" font-weight="700" fill="{ACC}">{esc(tag)}</text>'
            mx = 150 + len(tag) * 7.8 + 12
        b.append(f'<g class="fade" style="animation-delay:{d}s">'
                 f'<rect x="52" y="{y - 5}" width="12" height="12" rx="3" fill="{LV[4] if i == 0 else LV[3]}"/>'
                 f'<text x="76" y="{y + 5}" font-size="13" fill="{LV[3]}">{h}</text>{parts}'
                 f'<text x="{mx}" y="{y + 5}" font-size="13" fill="{TXT}">{esc(msg)}</text>'
                 f'<text x="856" y="{y + 5}" font-size="12" text-anchor="end" fill="{DIM}">{esc(when)}</text></g>')
    return svg(W, H, "".join(b), "About Fuzail Faraz")


# ----------------------------------------------------------- stats + langs
def stats_langs(total, prof):
    W, H = 900, 290
    b = [card(0, 0, 440, H), card(460, 0, 440, H), title_bar("Stats", "last 12 months")]
    vals = [("Contribs", total), ("PRs", prof["prs"]), ("Issues", prof["issues"]),
            ("Stars", prof["stars"]), ("Repos", prof["repos"])]
    mx = max(v for _, v in vals) or 1
    base = 222
    for i, (lab, v) in enumerate(vals):
        x = 40 + i * 78
        n = math.ceil(8 * math.log(v + 1) / math.log(mx + 1)) if v else 0
        for r in range(n):
            for c in range(3):
                lvl = 4 if r >= n - 3 else (3 if r >= n - 6 else 2)
                b.append(cell(x + c * 17, base - (r + 1) * 16, 14, lvl, 0.3 + i * 0.12 + r * 0.07, tw=r * 0.3 + i))
        if not n:
            for c in range(3):
                b.append(f'<rect x="{x + c * 17}" y="{base - 14}" width="14" height="14" rx="2.2" fill="{LV[0]}"/>')
        b.append(f'<text x="{x + 24}" y="{base - max(n, 1) * 16 - 8}" font-size="16" font-weight="700" '
                 f'text-anchor="middle" fill="{TXT}">{v}</text>')
        b.append(f'<text x="{x + 24}" y="{base + 24}" font-size="12" text-anchor="middle" fill="{DIM}">{lab}</text>')
    b.append(f'<text x="220" y="{base + 46}" font-size="10" text-anchor="middle" fill="{DIM}">log scale</text>')

    # languages (waffle)
    langs = sorted(prof["langs"].items(), key=lambda kv: -kv[1])[:6]
    tot = sum(n for _, n in langs)
    raw = [n * 100 / tot for _, n in langs]
    pct = [int(r) for r in raw]
    for i in sorted(range(len(raw)), key=lambda i: -(raw[i] - pct[i]))[:100 - sum(pct)]:
        pct[i] += 1
    pal = ["#4ade80", "#2ea043", "#1a7f37", "#0e4a23", "#2f6f55", "#8fb5a0"]
    b.append(title_bar("Languages", "by repository", x=484))
    seq = [i for i, p in enumerate(pct) for _ in range(p)]
    for k, li in enumerate(seq):
        r, c = divmod(k, 10)
        b.append(f'<rect class="pop" x="{488 + c * 19}" y="{62 + r * 19}" width="16" height="16" rx="2.6" '
                 f'fill="{pal[li]}" style="animation-delay:{0.3 + k * 0.012:.2f}s"/>')
    for i, ((name, _), pc) in enumerate(zip(langs, pct)):
        y = 82 + i * 28
        b.append(f'<g class="fade" style="animation-delay:{0.6 + i * 0.15}s">'
                 f'<rect x="700" y="{y - 11}" width="13" height="13" rx="2.6" fill="{pal[i]}"/>'
                 f'<text x="722" y="{y}" font-size="13" fill="{TXT}">{esc(name[:14])}</text>'
                 f'<text x="876" y="{y}" font-size="13" font-weight="700" text-anchor="end" fill="{TXT}">{pc}%</text></g>')
    b.append(f'<text x="488" y="{H - 14}" font-size="10" fill="{DIM}">1 square = 1%</text>')
    return svg(W, H, "".join(b), "Stats and languages")


# --------------------------------------------------------- contributions --
def contributions(cells, total, st):
    W, H = 900, 250
    first = dt.date.fromisoformat(cells[0]["date"])
    p, s, x0, y0 = 12, 10, 48, 70
    b = [card(0, 0, W, H), title_bar("Contributions", "last 12 months")]
    seen, last_col = set(), -9
    best_s, best_e = st["best"][1], st["best"][2]
    for c in cells:
        d = dt.date.fromisoformat(c["date"])
        col, row = (d - first).days // 7, (d.weekday() + 1) % 7
        x, y = x0 + col * p, y0 + row * p
        if d.day <= 7 and d.month not in seen and row == 0 or (col == 0 and d.month not in seen):
            seen.add(d.month)
            if col - last_col < 3:
                continue
            last_col = col
            b.append(f'<text x="{x}" y="{y0 - 10}" font-size="11" fill="{DIM}">{d.strftime("%b")}</text>')
        lvl = c["level"]
        if lvl == 0:
            b.append(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="2.2" fill="{LV[0]}"/>')
            continue
        ex = ""
        if best_s and best_s <= d <= best_e:
            ex = f'stroke="{TXT}" stroke-width="1.2"'
        b.append(cell(x, y, s, lvl, 0.2 + col * 0.035 + row * 0.01, tw=col * 0.09, extra=ex))
    last = dt.date.fromisoformat(cells[-1]["date"])
    lc, lr = (last - first).days // 7, (last.weekday() + 1) % 7
    b.append(f'<rect class="blink" x="{x0 + lc * p - 2}" y="{y0 + lr * p - 2}" width="{s + 4}" height="{s + 4}" '
             f'rx="3" fill="none" stroke="{ACC}" stroke-width="1.4"/>')
    for r, lab in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        b.append(f'<text x="22" y="{y0 + r * p + 9}" font-size="10" fill="{DIM}">{lab}</text>')
    by = y0 + 7 * p + 22
    b.append(f'<text x="{x0}" y="{by}" font-size="13" fill="{TXT}">{total} contributions in the last year</text>')
    lx = x0 + 636 - 150
    b.append(f'<text x="{lx - 32}" y="{by}" font-size="11" fill="{DIM}">Less</text>')
    for i in range(5):
        b.append(f'<rect x="{lx + i * 14}" y="{by - 10}" width="10" height="10" rx="2" fill="{LV[i]}"/>')
    b.append(f'<text x="{lx + 76}" y="{by}" font-size="11" fill="{DIM}">More</text>')
    b.append(f'<rect x="{x0 + 636 + 20}" y="62" width="1.5" height="130" fill="{BORDER}"/>')
    sx = x0 + 636 + 38
    cur, bd = st["cur"], st["best"]
    first_d = dt.date.fromisoformat(cells[0]["date"])
    cur_rng = f"{fd(cur[1])} - {fd(cur[2])}" if cur[0] else "-"
    items = [("Total contributions", str(total), f"{fd(first_d)} - Present", TXT),
             ("Current streak", f"{cur[0]} days", cur_rng, TXT),
             ("Longest streak", f"{bd[0]} days", f"{fd(bd[1])} - {fd(bd[2])}" if bd[0] else "-", LV[4])]
    for i, (lab, val, sub, col) in enumerate(items):
        y = 76 + i * 46
        b.append(f'<g class="fade" style="animation-delay:{0.8 + i * 0.25}s">'
                 f'<text x="{sx}" y="{y}" font-size="11" fill="{DIM}">{lab}</text>'
                 f'<text x="{sx}" y="{y + 19}" font-size="19" font-weight="700" fill="{col}">{val}</text>'
                 f'<text x="{sx}" y="{y + 32}" font-size="9" fill="{DIM}">{esc(sub)}</text></g>')
    return svg(W, H, "".join(b), f"{total} contributions in the last year")


# -------------------------------------------------------------- projects --
PROJECTS = [
    ("BawarchiKhana", "BawarchiKhana", "AI cooking assistant for South Asian kitchens. Type, speak in Urdu or scan your ingredients.", ["TypeScript", "NestJS", "Gemini"]),
    ("FIFAWC2026_Predictions", "FIFA WC 2026 Analytics", "World Cup match predictions and tournament simulation with explainable ML.", ["Python", "XGBoost", "SHAP"]),
    ("TrendDetector", "Trend Detector", "20 years of pollution and rainfall trends across 8 Pakistani cities. NASA Space Apps 2026 team project.", ["Python", "JavaScript", "D3"]),
    ("SmogLysis", "SmogLysis", "Air quality data warehouse for 9 Pakistani cities with SQL star schema and OLAP views.", ["Python", "MySQL", "OLAP"]),
    ("pehchaan", "Pehchaan", "Career guidance through games and scenarios, ML-ranked matches explained by Gemini.", ["Python", "React", "scikit-learn"]),
    ("OutbreakWatch", "Outbreak Watch", "Early-warning app that clusters symptom reports by sector so doctors can spot outbreaks.", ["React", "Node.js", "Capacitor"]),
]


def project_cards():
    for rep, name, desc, tags in PROJECTS:
        W, H = 440, 150
        rng = random.Random(rep)
        b = [card(0, 0, W, H)]
        gx, gy = 306, 22
        for c in range(11):
            for r in range(5):
                lvl = rng.choice([0, 0, 1, 1, 2, 3, 4])
                x, y = gx + c * 11, gy + r * 11
                if lvl:
                    b.append(cell(x, y, 8, lvl, 0.2 + c * 0.05, tw=rng.random() * 4))
                else:
                    b.append(f'<rect x="{x}" y="{y}" width="8" height="8" rx="2" fill="{LV[0]}"/>')
        b.append(f'<text x="24" y="38" font-size="16" font-weight="700" fill="{TXT}">{esc(name)}</text>')
        for i, line in enumerate(textwrap.wrap(desc, 38)[:3]):
            b.append(f'<text x="24" y="{66 + i * 17}" font-size="12" fill="{DIM}">{esc(line)}</text>')
        x = 24
        for t in tags:
            w = len(t) * 7 + 18
            b.append(f'<rect x="{x}" y="112" width="{w}" height="22" rx="11" fill="{PANEL}" stroke="{LV[2]}"/>'
                     f'<text x="{x + w / 2}" y="127" font-size="11" text-anchor="middle" fill="{ACC}">{esc(t)}</text>')
            x += w + 8
        b.append(f'<text class="tw" x="416" y="127" font-size="12" text-anchor="end" fill="{ACC}">open →</text>')
        open(os.path.join(OUT, f"proj_{rep.lower()}.svg"), "w").write(svg(W, H, "".join(b), name))


# ---------------------------------------------------------------- skills --
SKILLS = [
    ("Machine learning", ["scikit-learn", "XGBoost", "SHAP", "K-Means", "Model evaluation"]),
    ("Data", ["SQL", "Data warehousing", "OLAP", "Jupyter", "Streamlit"]),
    ("GenAI", ["Gemini API", "RAG"]),
    ("Web & backend", ["TypeScript", "React", "NestJS", "Prisma", "Firebase"]),
    ("Foundations", ["OOP", "Data structures", "CPU scheduling", "x86-64 Assembly"]),
]


def skills():
    W = 900
    b, y, n = [], 70, 0
    for lab, items in SKILLS:
        b.append(f'<text x="28" y="{y + 15}" font-size="12" fill="{DIM}">{esc(lab)}</text>')
        x = 190
        for t in items:
            w = len(t) * 7.4 + 22
            lvl = [2, 3, 4][n % 3]
            b.append(f'<g class="pop" style="animation-delay:{0.2 + n * 0.07:.2f}s">'
                     f'<rect x="{x}" y="{y}" width="{w:.0f}" height="24" rx="6" fill="{PANEL}" stroke="{LV[lvl]}"/>'
                     f'<rect x="{x + 8}" y="{y + 8}" width="8" height="8" rx="2" fill="{LV[lvl]}"/>'
                     f'<text x="{x + 22}" y="{y + 16}" font-size="12" fill="{TXT}">{esc(t)}</text></g>')
            x += w + 10
            n += 1
        y += 40
    H = y + 16
    return svg(W, H, card(0, 0, W, H) + title_bar("Toolbox", "what I build with") + "".join(b), "Skills")


# --------------------------------------------------------------- contact --
def contact():
    W, H = 900, 120
    rng = random.Random(3)
    b = [card(0, 0, W, H)]
    b.append(typed(30, 48, f'<tspan fill="{ACC}">~/fuzailfaraz</tspan><tspan fill="{DIM}"> $ git push origin collab</tspan>',
                   38, 0.3, 14, 0.05))
    b.append(f'<text class="fade" style="animation-delay:2.2s" x="30" y="84" font-size="16" font-weight="700" '
             f'fill="{TXT}">Open to internships · hackathons · collabs</text>')
    for c in range(14):
        for r in range(3):
            lvl = rng.choice([1, 2, 3, 4, 4])
            b.append(cell(686 + c * 14, 30 + r * 14, 10, lvl, 1 + c * 0.05, tw=c * 0.2))
    return svg(W, H, "".join(b), "Contact")


# ------------------------------------------------------------------ main --
def write(name, content):
    open(os.path.join(OUT, name), "w", encoding="utf8").write(content)


def main():
    cells, prof = load()
    total = sum(c["count"] for c in cells) or sum(c["level"] for c in cells)
    st = streaks(cells)
    write("header.svg", header())
    write("about.svg", about(total, st, prof["langs"]))
    write("stats.svg", stats_langs(total, prof))
    write("contributions.svg", contributions(cells, total, st))
    project_cards()
    write("skills.svg", skills())
    write("contact.svg", contact())
    print(f"ok: {total} contributions, best streak {st['best'][0]}, current {st['cur'][0]}")


if __name__ == "__main__":
    main()
