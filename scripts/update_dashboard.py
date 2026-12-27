#!/usr/bin/env python3
"""Refresh the profile cards from public GitHub repository metadata only."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
import os
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

OWNER = "AnantAgrawal29"
OUT = Path(__file__).resolve().parents[1] / "assets" / "terminal"
BG = "#100d1b"
BORDER = "#493176"
TEXT = "#e9d5ff"
MUTED = "#b5a7d0"
ACCENT = "#c4b5fd"
CYAN = "#67e8f9"
COLORS = {
    "JavaScript":"#f7df7b", "Python":"#79b9f5", "HTML":"#f29180",
    "CSS":"#c4b5fd", "Java":"#f3a467", "SCSS":"#e7a8d6",
    "Jupyter Notebook":"#ffb485", "TypeScript":"#83c5ff",
}

def fetch_public_repos():
    token = os.getenv("GH_TOKEN")
    headers = {"Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "profile-dashboard-generator"}
    if token:
        headers["Authorization"] = "Bearer " + token
    repos = []
    page = 1
    while True:
        url = (f"https://api.github.com/users/{quote(OWNER)}/repos"
               f"?type=owner&per_page=100&page={page}")
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise RuntimeError("Unexpected GitHub response; preserving last dashboard")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return repos

def collect(repos, today):
    public = [r for r in repos if r.get("private") is False
              and r.get("visibility") == "public"
              and r.get("owner", {}).get("login", "").lower() == OWNER.lower()]
    originals = [r for r in public if not r.get("fork") and not r.get("archived")]
    cutoff = today - timedelta(days=30)
    recent = sum(1 for r in public if r.get("pushed_at")
                 and cutoff < date.fromisoformat(r["pushed_at"][:10]) <= today)
    counts = Counter(r["language"] for r in originals if r.get("language"))
    return {
        "public": len(public), "originals": len(originals),
        "stars": sum(r.get("stargazers_count", 0) for r in public),
        "recent": recent, "langs": counts, "date": today.isoformat()
    }

def text(x, y, value, size=13, color=TEXT, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')

def card(title, description, inside):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 280" '
        'width="420" height="280" role="img" aria-labelledby="title desc">'
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>'
        '<style>text{font-family:ui-monospace,SFMono-Regular,Consolas,Liberation Mono,monospace}</style>'
        f'<rect x="1" y="1" width="418" height="278" rx="15" fill="{BG}" stroke="{BORDER}" stroke-width="2"/>'
        '<path d="M17 52H403" stroke="#493176"/>'
        '<rect x="18" y="19" width="4" height="19" rx="2" fill="#a78bfa"/>'
        + text(32, 34, title, 17, ACCENT, 700)
        + inside + '</svg>\n'
    )

def stats_svg(data):
    tiles = [
        (20, 66, data["public"], "Public repositories"),
        (216, 66, data["originals"], "Original repositories*"),
        (20, 147, data["stars"], "Stars received"),
        (216, 147, data["recent"], "Repos pushed / 30d"),
    ]
    inner = []
    for x, y, value, label in tiles:
        inner.append(f'<rect x="{x}" y="{y}" width="184" height="70" rx="9" fill="#1b142d" stroke="#493176"/>')
        inner.append(text(x+12, y+29, value, 27, CYAN, 700))
        inner.append(text(x+12, y+52, label, 11, TEXT, 500))
    inner.append(text(20, 240, "*Public, non-fork, non-archived repositories", 10.5, MUTED))
    inner.append(text(20, 259, "Snapshot: " + data["date"] + " UTC", 11, MUTED))
    desc = "; ".join(f"{label}: {value}" for _, _, value, label in tiles)
    return card("GITHUB / PUBLIC ACTIVITY", desc + "; UTC " + data["date"], "".join(inner))

def languages_svg(data):
    counts = data["langs"]
    total = sum(counts.values())
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0].casefold()))
    displayed = ranked[:5]
    if len(ranked) > 5:
        displayed.append(("Other", sum(n for _, n in ranked[5:])))
    inner = [text(20, 76, "Primary language · original repos with a language", 10.8, MUTED)]
    for i, (lang, n) in enumerate(displayed):
        y = 101 + i * 24
        pct = 100 * n / total
        color = COLORS.get(lang, "#a78bfa")
        # Count, not byte share or proficiency. Keep label width independent of the bar.
        label = lang if len(lang) <= 18 else lang[:17] + "…"
        inner.append(text(20, y, label, 11.5, TEXT, 500))
        inner.append(f'<rect x="159" y="{y-9}" width="154" height="9" rx="4.5" fill="#2a203e"/>')
        inner.append(f'<rect x="159" y="{y-9}" width="{154 * pct / 100:.2f}" height="9" rx="4.5" fill="{color}"/>')
        inner.append(text(400, y, f"{n} / {pct:.0f}%", 11.5, TEXT, 500, "end"))
    if not displayed:
        inner.append(text(20, 111, "No primary-language data available.", 13, TEXT))
    inner.append(text(20, 259, f"{total} original repos with a detected language", 11, MUTED))
    desc = "; ".join(f"{lang}: {n} repos" for lang, n in ranked)
    return card("LANGUAGES / REPOSITORY MIX", desc or "No language data", "".join(inner))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, help="Optional offline fixture of public repository metadata")
    parser.add_argument("--as-of", type=date.fromisoformat, default=datetime.now(timezone.utc).date())
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    repos = json.loads(args.snapshot.read_text(encoding="utf-8")) if args.snapshot else fetch_public_repos()
    data = collect(repos, args.as_of)
    # Do not overwrite known-good cards on a bad or unexpectedly empty response.
    if data["public"] == 0:
        raise RuntimeError("No public repos returned; preserving last dashboard")
    args.output.mkdir(parents=True, exist_ok=True)
    for name, content in (("github-stats.svg", stats_svg(data)), ("top-languages.svg", languages_svg(data))):
        temp = args.output / (name + ".tmp")
        temp.write_text(content, encoding="utf-8")
        temp.replace(args.output / name)
    print(json.dumps({**data, "langs": dict(data["langs"])}, ensure_ascii=False))

if __name__ == "__main__":
    main()
