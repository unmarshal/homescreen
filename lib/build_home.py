"""Build the browser homescreen, home.html, from the digest.

Reads digest.json, theme_stats.json, taxonomy.json, goals.json and items.jsonl from $HOMESCREEN_DATA, and writes
one self-contained HTML file with no external requests. Standard library only.
"""

import datetime as dt
import html
import json
import pathlib
import re
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import DATA, config, hidden_themes, read_jsonl  # noqa: E402
import hashlib  # noqa: E402
import base64  # noqa: E402

OUT = DATA
DEST = DATA / "home.html"

EXCLUDED_THEMES = hidden_themes(json.loads((DATA / "taxonomy.json").read_text(encoding="utf-8")))

PRIVATE_EVIDENCE = re.compile(config()["page"]["private_evidence"], re.I)


KIND_LABEL = {
    "web": "page",
    "article": "article",
    "youtube-video": "video",
    "github-repo": "repo",
    "hn": "HN thread",
    "hn-story": "HN story",
}

AREA_LABEL = {
    "politics-civic": "politics",
    "news-culture": "news",
    "learning": "learning",
    "work": "work",
    "hobby": "hobby",
    "faith": "faith",
}

RISING, STEADY, FADING = "rising", "steady", "fading"


def load(name):
    with open(OUT / name, encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return html.escape(str(s), quote=True)


def safe_url(url):
    """Return the URL if it is http(s), else None. Item links are the only
    external URLs the page carries."""
    if not url:
        return None
    parts = urllib.parse.urlsplit(url)
    if parts.scheme in ("http", "https") and parts.netloc:
        return url
    return None


def host(url):
    h = urllib.parse.urlsplit(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def link(url, text, cls=""):
    u = safe_url(url)
    c = f' class="{cls}"' if cls else ""
    if u is None:
        return f"<span{c}>{esc(text)}</span>"
    return f'<a{c} href="{esc(u)}">{esc(text)}</a>'


def minutes(m):
    m = int(m)
    if m < 60:
        return f"{m} min"
    h, r = divmod(m, 60)
    return f"{h} h {r} min" if r else f"{h} h"


def ago(then, today):
    days = (today - then).days
    if days < 1:
        return "today"
    if days < 14:
        return f"{days} days ago"
    if days < 60:
        return f"{days // 7} weeks ago"
    if days < 730:
        return f"{round(days / 30.4)} months ago"
    return f"{round(days / 365.25)} years ago"


def label_index(taxonomy, stats):
    """Map theme and tag ids to (theme_id, display name)."""
    idx = {}
    for th in taxonomy["themes"]:
        idx[th["id"]] = (th["id"], stats.get(th["id"], {}).get("name", th["name"]))
        for tag in th["tags"]:
            idx[tag["id"]] = (th["id"], tag["name"])
    return idx


def sparkline(weekly, start, recent_weeks=2, w=168, h=30):
    """A 13-week line: earlier weeks in the muted ink, the recent window in
    the accent, scaled to the theme's own peak, with a zero baseline. Strokes
    do not scale, so CSS may narrow the chart; the end dot is a round-capped
    zero-length line so it stays round."""
    n = len(weekly)
    pad = 3
    peak = max(weekly) or 1.0
    xs = [pad + i * (w - 2 * pad) / (n - 1) for i in range(n)]
    ys = [h - pad - (v / peak) * (h - 2 * pad) for v in weekly]
    pts = [f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys)]
    cut = n - recent_weeks - 1
    early = " ".join(pts[: cut + 1])
    late = " ".join(pts[cut:])
    weeks = [(start + dt.timedelta(days=7 * i)).strftime("%-d %b") for i in range(n)]
    data = ";".join(f"{d}|{round(v)}" for d, v in zip(weeks, weekly))
    lx, ly = xs[-1], ys[-1]
    return (
        f'<svg class="spark" width="{w}" height="{h}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" '
        f'data-w="{esc(data)}" data-pad="{pad}" tabindex="0" role="img" '
        f'aria-label="weekly signal, {esc(", ".join(f"{d} {round(v)}" for d, v in zip(weeks, weekly)))}">'
        f'<line class="base" x1="{pad}" x2="{w - pad}" y1="{h - pad + 0.5}" y2="{h - pad + 0.5}"/>'
        f'<polyline class="early" points="{early}"/>'
        f'<polyline class="late" points="{late}"/>'
        f'<line class="end" x1="{lx:.1f}" x2="{lx:.1f}" y1="{ly:.1f}" y2="{ly:.1f}"/>'
        f'<line class="cross" x1="0" x2="0" y1="{pad}" y2="{h - pad}" visibility="hidden"/>'
        f"</svg>"
    )


def trend_mark(label, ratio):
    shapes = {
        RISING: '<path d="M4 1 L7.5 7 L0.5 7 Z"/>',
        FADING: '<path d="M4 7 L7.5 1 L0.5 1 Z"/>',
        STEADY: '<rect x="0.5" y="3" width="7" height="2" rx="1"/>',
    }
    return (
        f'<span class="trend {label}"><svg width="8" height="8" viewBox="0 0 8 8" '
        f'aria-hidden="true">{shapes[label]}</svg><span class="tw">{label} </span>'
        f'<span class="num">{ratio:.1f}&times;</span></span>'
    )


def render(digest, stats_doc, taxonomy, goals):
    stats = stats_doc["themes"]
    # Only a host the owner actually visited makes a model-written saved link clickable; an HN-only host does not.
    known_hosts = {host("https://" + it["host"]) for it in read_jsonl(DATA / "items.jsonl")
                   if it.get("host") and it["role"] != "feed"}
    today = dt.date.fromisoformat(digest["date"])
    labels = label_index(taxonomy, stats)
    goal_by_id = {g["id"]: g for g in goals}
    week0 = dt.date.fromisoformat(stats_doc["start"])

    def theme_name(tid):
        return stats.get(tid, {}).get("name") or labels.get(tid, (tid, tid))[1]

    def goal_title(gid):
        g = goal_by_id.get(gid)
        if not gid:
            return ""
        return (g or {}).get("title") or gid.replace("-", " ")

    trend_of = {tid: s["trend_label"] for tid, s in stats.items()}

    # 1. Today
    picks = digest["today"]
    total = sum(p["minutes"] for p in picks)
    rows = []
    for i, p in enumerate(picks, 1):
        rows.append(
            f'<li class="pick">'
            f'<span class="pn">{i}</span>'
            f'<div class="pbody">'
            f'<div class="ptitle">{link(p["url"], p["title"])}</div>'
            f'<div class="pwhy">{esc(p["why_now"])}</div>'
            f"</div>"
            f'<div class="pmeta">'
            f'<div class="pverb"><b>{esc(p["return"].capitalize())}</b> '
            f'<span class="num">{minutes(p["minutes"])}</span></div>'
            f'<div>{esc(KIND_LABEL.get(p["kind"], p["kind"]))} &middot; {esc(host(p["url"]))}</div>'
            f'<div class="pgoal">{esc(goal_title(p["goal"]))}</div>'
            f"</div></li>"
        )
    today_html = (
        f'<section class="today"><h2>Today <span class="sub">'
        f'{len(picks)} picks &middot; {minutes(total)}</span></h2>'
        f'<ol class="picks">{"".join(rows)}</ol></section>'
    )

    # 2. From Hacker News
    hn = digest.get("hn") or []
    hn_rows = []
    for h in hn:
        meta = [f'<span class="num">{int(h["points"])} points</span>']
        if h.get("hn_url"):
            meta.append(link(h["hn_url"], f'{int(h["comments"])} comments', "disc"))
        else:
            meta.append(f'<span class="num">{int(h["comments"])} comments</span>')
        meta.append(f'<span class="verb">{esc(h["return"])} <span class="num">{int(h["minutes"])}m</span></span>')
        g = goal_title(h.get("goal"))
        if g:
            meta.append(f'<span class="g">{esc(g)}</span>')
        hn_rows.append(
            f'<li><div class="hntitle">{link(h["url"], h["title"])}</div>'
            f'<div class="hnmeta">{" &middot; ".join(meta)}</div>'
            f'<div class="hnwhy">{esc(h["hook"])}</div></li>'
        )
    hn_html = (
        f'<section class="hnsec"><h2>From Hacker News '
        f'<span class="sub">today\'s front page, read against your goals</span></h2>'
        f'<ul class="hnlist">{"".join(hn_rows)}</ul></section>'
    ) if hn_rows else ""

    # 3. Goals
    today_by_goal = {p["goal"]: p for p in picks}
    shelves = {s["goal"]: s["items"] for s in digest["shelves"]}
    cards = []
    for g in goals:
        chips = []
        seen = set()
        for tid in g["themes"]:
            if tid in seen or tid not in labels or labels[tid][0] in EXCLUDED_THEMES:
                continue
            seen.add(tid)
            name = labels[tid][1]
            name = re.sub(r"\s*\(.*\)$", "", name)
            chips.append(f'<span class="chip">{esc(name)}</span>')
        items = []
        tp = today_by_goal.get(g["id"])
        if tp:
            items.append(
                f'<li class="ontoday"><span class="tag">today</span> '
                f'{link(tp["url"], tp["title"])}</li>'
            )
        for it in shelves.get(g["id"], []):
            items.append(
                f'<li>{link(it["url"], it["title"])}'
                f'<div class="imeta"><span class="verb">{esc(it["return"])} '
                f'<span class="num">{int(it["minutes"])}m</span></span> '
                f'{esc(it["hook"])}</div></li>'
            )
        ev = [e for e in g["evidence"] if not PRIVATE_EVIDENCE.search(e)]
        ev_html = "".join(f"<li>{esc(e)}</li>" for e in ev)
        cards.append(
            f'<article class="goal">'
            f'<header><h3>{esc(goal_title(g["id"]))}</h3>'
            f'<span class="conf {esc(g["confidence"])}">{esc(g["confidence"])}</span></header>'
            f'<p class="stmt">{esc(g["statement"])}</p>'
            f'<div class="chips">{"".join(chips)}</div>'
            f'<ul class="shelf">{"".join(items)}</ul>'
            f'<details><summary>why I think so ({len(ev)})</summary><ul class="ev">{ev_html}</ul></details>'
            f"</article>"
        )
    goals_html = (
        f'<section><h2>Goals <span class="sub">inferred, tell me yours</span></h2>'
        f'<div class="goals">{"".join(cards)}</div></section>'
    )

    # 4. Unfinished, from what you saved, open questions, watch
    unf = "".join(
        f'<li>{link(u["url"], u["title"])}'
        f'<div class="imeta"><span class="verb">{esc(KIND_LABEL.get(u["kind"], u["kind"]))} &middot; '
        f'<span class="num">{int(u["minutes_left"])}m left</span></span> {esc(u["hook"])}</div></li>'
        for u in digest["unfinished"]
    )
    saved = []
    for s in digest["from_saved"]:
        when = dt.date.fromisoformat(s["saved"])
        u = safe_url(s.get("url"))
        # A model wrote this link; it is clickable only on a host the owner has visited.
        if u and host(u) not in known_hosts:
            u = None
        src = f' &middot; {link(u, host(u))}' if u else ""
        saved.append(
            f'<li><div class="stitle">{esc(s["title"])}</div>'
            f'<div class="smeta"><span class="when">saved {esc(ago(when, today))}</span> '
            f'&middot; {when.strftime("%-d %b %Y")} &middot; '
            f'<code>{esc(s["page"])}</code>{src}</div>'
            f'<div class="swhy">{esc(s["why_now"])}</div>'
            f'<div class="sgoal">{esc(goal_title(s["goal"]))}</div></li>'
        )
    oq = []
    for q in digest["open_questions"]:
        last = dt.date.fromisoformat(q["last"]).strftime("%-d %b")
        oq.append(
            f'<article class="oq"><h4>{esc(q["question"])}</h4>'
            f'<div class="smeta">last asked {last} &middot; {esc(theme_name(q["theme"]))}</div>'
            f'<p>{esc(q["next_step"])}</p></article>'
        )
    watch = "".join(
        f'<li><div class="stitle">{esc(w["topic"])}</div><div class="swhy">{esc(w["why"])}</div></li>'
        for w in digest["watch"]
    )
    # An empty section is left out rather than drawn as an empty box.
    mid = (
        (f'<section class="unf"><h2>Unfinished</h2><ul class="list">{unf}</ul></section>' if unf else "")
        + (f'<section class="saved"><h2>From what you saved '
           f'<span class="sub">saved, never reopened, and now it bears on something</span></h2>'
           f'<ul class="list">{"".join(saved)}</ul></section>' if saved else "")
    )
    mid_html = (
        (f'<div class="mid">{mid}</div>' if mid else "")
        + f'<section><h2>Open questions <span class="sub">asked, not yet answered</span></h2>'
        f'<div class="oqs">{"".join(oq)}</div></section>'
        f'<section><h2>Watch <span class="sub">check, don\'t read</span></h2>'
        f'<ul class="watch">{watch}</ul></section>'
    )

    # 5. Interest map
    order = {RISING: 0, STEADY: 1, FADING: 2}
    themes = [(tid, s) for tid, s in stats.items() if tid not in EXCLUDED_THEMES]
    themes.sort(key=lambda kv: (order[trend_of[kv[0]]], -kv[1]["trend"]))
    live_rows, fade_rows = [], []
    for tid, s in themes:
        t = trend_of[tid]
        last = dt.date.fromisoformat(s["last_seen"])
        last_txt = "today" if last == today else last.strftime("%-d %b")
        if t == FADING:
            fade_rows.append(
                f"<tr><td class='tn'>{esc(s['name'])}</td>"
                f"<td>{sparkline(s['weekly'], week0, w=120, h=22)}</td>"
                f"<td class='num r'>{round(100 * s['recent'] / (max(s['weekly']) or 1))}%</td>"
                f"<td class='num r muted'>{last_txt}</td></tr>"
            )
        else:
            live_rows.append(
                f"<tr class='{t}'><td class='tn'>{esc(s['name'])}</td>"
                f"<td class='muted area'>{esc(AREA_LABEL.get(s['area'], s['area']))}</td>"
                f"<td>{sparkline(s['weekly'], week0)}</td>"
                f"<td class='num r'>{round(s['recent'])}</td>"
                f"<td class='num r muted prior'>{round(s['prior'])}</td>"
                f"<td>{trend_mark(t, s['trend'])}</td>"
                f"<td class='num r muted seen'>{last_txt}</td></tr>"
            )
    fading_notes = "".join(f"<li>{esc(x)}</li>" for x in digest["fading"])
    weekly_table_rows = "".join(
        f"<tr><td>{esc(s['name'])}</td>"
        + "".join(f"<td class='num r'>{round(v)}</td>" for v in s["weekly"])
        + "</tr>"
        for tid, s in themes
    )
    week_heads = "".join(
        f"<th class='r'>{(week0 + dt.timedelta(days=7 * i)).strftime('%-d %b')}</th>"
        for i in range(13)
    )
    map_html = (
        f'<section class="map"><h2>Interest map <span class="sub">13 weeks, '
        f'{week0.strftime("%-d %b")} to {today.strftime("%-d %b")}; each line scaled to its own peak, '
        f'the last two weeks in blue</span></h2>'
        f'<div class="mapgrid"><div>'
        f'<div class="tscroll"><table class="themes"><thead><tr><th>theme</th><th class="area">area</th><th>weekly signal</th>'
        f'<th class="r">last 2 wk</th><th class="r prior">before</th><th>trend</th><th class="r seen">last seen</th>'
        f"</tr></thead><tbody>{''.join(live_rows)}</tbody></table></div>"
        f'<p class="legend">"Last 2 wk" is the average of the last two weeks, "before" the average of the '
        f"eleven weeks before it. Rising: at least 1.5&times; before. Fading: under two-thirds of it, "
        f"or under a third of a peak three or more weeks back. "
        f"Figures are weekly signal (visits weighted by engagement).</p>"
        f"</div><div>"
        f'<h3 class="fh">Fading</h3>'
        f'<div class="tscroll"><table class="themes fade"><thead><tr><th>theme</th><th>weekly signal</th>'
        f'<th class="r">now, of peak</th><th class="r">last seen</th></tr></thead><tbody>{"".join(fade_rows)}</tbody></table></div>'
        f'<ul class="fnotes">{fading_notes}</ul>'
        f"</div></div>"
        f'<details class="tv"><summary>weekly figures as a table</summary>'
        f'<div class="tscroll"><table class="wk"><thead><tr><th>theme</th>{week_heads}</tr></thead>'
        f"<tbody>{weekly_table_rows}</tbody></table></div></details>"
        f"</section>"
    )

    head = (
        f'<header class="top"><div><h1>{today.strftime("%A")} '
        f'<span class="date">{today.strftime("%-d %B %Y")}</span></h1></div>'
        f'<div class="src">from your browser history and Hacker News, {week0.strftime("%-d %b")} to '
        f'{today.strftime("%-d %b")} &middot; your own work is left out</div></header>'
    )

    script_hash = "sha256-" + base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()
    return PAGE.replace("/*SCRIPTHASH*/", script_hash).replace("/*CSS*/", CSS).replace("/*JS*/", JS).replace(
        "<!--BODY-->", head + today_html + hn_html + goals_html + mid_html + map_html
    ).replace("<!--TITLE-->", f"Home, {today.strftime('%-d %b')}")


CSS = r"""
:root{
  color-scheme: light dark;
  --page:#f9f9f7; --surface:#fcfcfb; --ink:#0b0b0b; --ink2:#52514e; --muted:#76746e;
  --rule:#e4e3df; --rule2:#efeeea; --accent:#2a78d6; --accent-ink:#1d5fb0; --chip:#efeeea;
  --today:#fcfcfb;
}
@media (prefers-color-scheme: dark){
  :root{
    --page:#0d0d0d; --surface:#161615; --ink:#f0efec; --ink2:#c3c2b7; --muted:#8f8d86;
    --rule:#2c2c2a; --rule2:#222220; --accent:#3987e5; --accent-ink:#7fb2f0; --chip:#232321;
    --today:#161615;
  }
}
*{box-sizing:border-box}
html{background:var(--page);color:var(--ink);
  font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
body{margin:0 auto;max-width:1360px;padding:28px 40px 64px}
a{color:var(--ink);text-decoration:none;border-bottom:1px solid var(--rule)}
a:hover{color:var(--accent-ink);border-bottom-color:var(--accent)}
a:visited{color:var(--ink2)}
.num{font-variant-numeric:tabular-nums}
.muted{color:var(--muted)}
code{font:12px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:var(--ink2)}
h1{font-size:22px;font-weight:600;margin:0;letter-spacing:-.01em}
h1 .date{font-weight:400;color:var(--ink2)}
h2{font-size:13px;font-weight:600;text-transform:uppercase;letter-spacing:.06em;margin:0 0 10px;
  color:var(--ink)}
h2 .sub{text-transform:none;letter-spacing:0;font-weight:400;color:var(--muted);margin-left:8px}
section{margin-top:34px}
.top{display:flex;justify-content:space-between;align-items:baseline;border-bottom:1px solid var(--rule);
  padding-bottom:12px}
.src{color:var(--muted);font-size:12.5px}

/* Today */
.today{margin-top:20px}
.picks{list-style:none;margin:0;padding:0;border-top:2px solid var(--ink)}
.pick{display:grid;grid-template-columns:34px 1fr 300px;gap:18px;padding:13px 0 14px;
  border-bottom:1px solid var(--rule)}
.pn{font-size:20px;font-weight:300;color:var(--muted);font-variant-numeric:tabular-nums;line-height:1.2}
.ptitle{font-size:18px;font-weight:600;line-height:1.3;letter-spacing:-.005em}
.ptitle a{border-bottom:none}
.ptitle a:hover{border-bottom:1px solid var(--accent)}
.pwhy{color:var(--ink2);margin-top:4px;font-size:14.5px;max-width:860px}
.pmeta{font-size:12.5px;color:var(--ink2);line-height:1.5;border-left:1px solid var(--rule);padding-left:14px}
.pverb{color:var(--ink);font-size:13.5px}
.pverb b{font-weight:600}

/* Hacker News */
.hnsec{margin-top:28px}
.hnlist{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,1fr);gap:0 40px;
  border-top:1px solid var(--rule)}
.hnlist li{padding:10px 0 11px;border-bottom:1px solid var(--rule2)}
.hntitle{font-size:15px;font-weight:600;line-height:1.3}
.hntitle a{border-bottom:none}
.hntitle a:hover{border-bottom:1px solid var(--accent)}
.hnmeta{font-size:12px;color:var(--ink2);margin-top:3px}
.hnmeta .disc{border-bottom:none}
.hnwhy{font-size:13px;color:var(--ink2);margin-top:3px}

/* Goals */
.goals{display:grid;grid-template-columns:repeat(4,1fr);gap:0;border-top:1px solid var(--rule)}
.goal{padding:12px 16px 12px 0;border-bottom:1px solid var(--rule)}
.goal:not(:nth-child(4n+1)){padding-left:16px;border-left:1px solid var(--rule2)}
.goal h3{font-size:15px;font-weight:600;margin:0;line-height:1.3}
.conf{display:block;font-size:11px;color:var(--muted);white-space:nowrap;margin-top:1px}
.conf::before{content:"confidence "}
.stmt{font-size:12.5px;color:var(--ink2);margin:5px 0 7px;line-height:1.4}
.chips{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:8px}
.chip{font-size:11px;color:var(--ink2);background:var(--chip);border-radius:3px;padding:0 5px}
.shelf,.list,.ev,.watch,.fnotes{list-style:none;margin:0;padding:0}
.shelf li{padding:5px 0;border-top:1px dotted var(--rule);font-size:13px;line-height:1.35}
.shelf li a{font-weight:500}
.imeta{font-size:12px;color:var(--ink2);margin-top:2px}
.verb{color:var(--muted);margin-right:4px;white-space:nowrap}
.ontoday .tag{font-size:10.5px;text-transform:uppercase;letter-spacing:.05em;color:#fff;background:var(--accent);
  border-radius:3px;padding:1px 4px;margin-right:2px;vertical-align:1px}
details summary{cursor:pointer;color:var(--muted);font-size:11.5px;margin-top:6px;list-style:none}
details summary::-webkit-details-marker{display:none}
details summary::before{content:"+ "}
details[open] summary::before{content:"\2212  "}
.ev li{font-size:11.5px;color:var(--ink2);padding:3px 0;border-top:1px dotted var(--rule)}

/* middle */
.mid{display:grid;grid-template-columns:1fr 1.35fr;gap:40px}
.mid>section:only-child{grid-column:1/-1}
.list li{padding:8px 0;border-top:1px solid var(--rule);font-size:13.5px}
.list li a{font-weight:500}
.saved{background:var(--surface);border:1px solid var(--rule);border-left:3px solid var(--accent);
  padding:14px 18px 6px;margin-top:34px}
.saved h2{margin-bottom:6px}
.saved .list li:first-child{border-top:none}
.stitle{font-weight:600;font-size:14px}
.smeta{font-size:12px;color:var(--muted);margin-top:1px}
.smeta .when{color:var(--accent-ink);font-weight:500}
.swhy{font-size:13px;color:var(--ink2);margin-top:3px}
.sgoal{font-size:11.5px;color:var(--muted);margin-top:2px}
.sgoal::before{content:"goal: "}
.oqs{display:grid;grid-template-columns:repeat(3,1fr);gap:0 28px;border-top:1px solid var(--rule)}
.oq{padding:10px 0;border-bottom:1px solid var(--rule2)}
.oq h4{margin:0;font-size:14px;font-weight:600;line-height:1.3}
.oq p{margin:5px 0 0;font-size:12.5px;color:var(--ink2);line-height:1.45}
.watch{display:grid;grid-template-columns:repeat(4,1fr);gap:0 24px;border-top:1px solid var(--rule)}
.watch li{padding:9px 0}
.watch .stitle{font-size:13px}
.watch .swhy{font-size:12px}

/* map */
.mapgrid{display:grid;grid-template-columns:1fr 400px;gap:40px}
table{border-collapse:collapse;width:100%}
.themes th{font-size:11px;font-weight:500;color:var(--muted);text-align:left;padding:0 8px 4px 0;
  border-bottom:1px solid var(--rule)}
.themes td{padding:3px 10px 3px 0;border-bottom:1px solid var(--rule2);vertical-align:middle;font-size:13px}
.themes .tn{max-width:330px}
.r{text-align:right;white-space:nowrap}
.themes th.r{padding-right:10px}
tr.rising .tn{font-weight:500}
.spark{display:block;overflow:visible}
.spark *{vector-effect:non-scaling-stroke}
.spark .base{stroke:var(--rule);stroke-width:1}
.spark .early{fill:none;stroke:var(--muted);stroke-width:1.5;stroke-linejoin:round;stroke-linecap:round}
.spark .late{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.spark .end{stroke:var(--accent);stroke-width:5;stroke-linecap:round}
.spark .cross{stroke:var(--ink2);stroke-width:1;stroke-dasharray:2 2}
.spark:focus{outline:1px dotted var(--muted);outline-offset:2px}
.trend{font-size:12.5px;white-space:nowrap;color:var(--ink2)}
.trend svg{margin-right:5px;vertical-align:0}
.trend.rising svg{fill:var(--accent)}
.trend.steady svg,.trend.fading svg{fill:var(--muted)}
.trend.rising{color:var(--ink)}
.legend{font-size:11.5px;color:var(--muted);margin-top:8px}
.fh{font-size:12px;font-weight:600;margin:0 0 4px;color:var(--ink2)}
.fade td{font-size:12px;color:var(--ink2)}
.fnotes{margin-top:12px}
.fnotes li{font-size:12px;color:var(--ink2);padding:3px 0;border-top:1px dotted var(--rule)}
.tv{margin-top:10px}
.wk th,.wk td{font-size:11px;padding:2px 6px;border-bottom:1px solid var(--rule2);color:var(--ink2)}
.wk th{color:var(--muted);font-weight:500}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--page);font-size:11.5px;
  padding:3px 7px;border-radius:4px;display:none;white-space:nowrap;z-index:9;
  font-variant-numeric:tabular-nums}
@media (max-width:1100px){
  .goals{grid-template-columns:repeat(2,1fr)}
  .goal:not(:nth-child(4n+1)){padding-left:0;border-left:none}
  .goal:nth-child(2n){padding-left:16px;border-left:1px solid var(--rule2)}
  .mid,.mapgrid{grid-template-columns:1fr}
  .mid>*,.mapgrid>*{min-width:0}
  .oqs,.watch{grid-template-columns:repeat(2,1fr)}
  .pick{grid-template-columns:28px 1fr}
  .pmeta{grid-column:2;border-left:none;padding-left:0}
}
@media (max-width:640px){
  body{padding:16px 16px 48px}
  .top{display:block}
  .src{margin-top:4px}
  h1 .date{white-space:nowrap}
  .goals,.oqs,.watch,.hnlist{grid-template-columns:1fr}
  .goal:nth-child(2n){padding-left:0;border-left:none}
  .goal{padding-right:0}
  .pick{grid-template-columns:24px 1fr;gap:6px 10px}
  .ptitle{font-size:16.5px}
  .tscroll{overflow-x:auto}
  .themes .area,.themes .prior,.themes:not(.fade) .seen,.trend .tw{display:none}
  .themes .tn{min-width:110px}
  .themes .spark{width:100px}
  .fade .spark{width:84px}
}
"""

JS = r"""
(function(){
  var tip=document.getElementById('tip');
  function show(svg,i,cx,cy){
    var w=svg.getAttribute('data-w').split(';'),p=w[i].split('|');
    tip.textContent='week of '+p[0]+': '+p[1];
    tip.style.display='block';
    tip.style.left=(cx+12)+'px';tip.style.top=(cy-28)+'px';
  }
  function idx(svg,clientX){
    var r=svg.getBoundingClientRect(),pad=+svg.getAttribute('data-pad'),
        n=svg.getAttribute('data-w').split(';').length,
        f=(clientX-r.left-pad)/(r.width-2*pad);
    return Math.max(0,Math.min(n-1,Math.round(f*(n-1))));
  }
  function cross(svg,i){
    var r=svg.viewBox.baseVal,pad=+svg.getAttribute('data-pad'),
        n=svg.getAttribute('data-w').split(';').length,
        x=pad+i*(r.width-2*pad)/(n-1),c=svg.querySelector('.cross');
    c.setAttribute('x1',x);c.setAttribute('x2',x);c.setAttribute('visibility','visible');
  }
  document.querySelectorAll('svg.spark').forEach(function(svg){
    var n=svg.getAttribute('data-w').split(';').length,cur=n-1;
    svg.addEventListener('mousemove',function(e){var i=idx(svg,e.clientX);cross(svg,i);show(svg,i,e.clientX,e.clientY);});
    svg.addEventListener('mouseleave',function(){tip.style.display='none';svg.querySelector('.cross').setAttribute('visibility','hidden');});
    svg.addEventListener('focus',function(){cur=n-1;var r=svg.getBoundingClientRect();cross(svg,cur);show(svg,cur,r.right,r.top+10);});
    svg.addEventListener('blur',function(){tip.style.display='none';svg.querySelector('.cross').setAttribute('visibility','hidden');});
    svg.addEventListener('keydown',function(e){
      if(e.key==='ArrowLeft'){cur=Math.max(0,cur-1);}else if(e.key==='ArrowRight'){cur=Math.min(n-1,cur+1);}else return;
      e.preventDefault();var r=svg.getBoundingClientRect(),pad=+svg.getAttribute('data-pad');
      cross(svg,cur);show(svg,cur,r.left+pad+cur*(r.width-2*pad)/(n-1),r.top+10);
    });
  });
})();
"""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src '/*SCRIPTHASH*/'; img-src data:">
<title><!--TITLE--></title>
<style>/*CSS*/</style></head>
<body><!--BODY--><div id="tip" role="tooltip"></div>
<script>/*JS*/</script></body></html>
"""


def main():
    """build_home.py [DIGEST OUT]: the page for digest.json, or for another digest (an A/B revision)."""
    digest = json.loads(open(sys.argv[1], encoding="utf-8").read()) if len(sys.argv) > 2 else load("digest.json")
    dest = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else DEST
    stats = load("theme_stats.json")
    taxonomy = load("taxonomy.json")
    goals = load("goals.json")["goals"]
    page = render(digest, stats, taxonomy, goals)
    dest.write_text(page, encoding="utf-8")
    print(f"wrote {dest} ({len(page):,} bytes)", file=sys.stderr)


if __name__ == "__main__":
    main()
