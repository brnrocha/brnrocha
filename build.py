"""Draws the profile README cards as SVGs from profile.json + public GitHub data, then writes README.md.

Run: python build.py   (needs fonttools + brotli; GITHUB_TOKEN optional, only lifts the API rate limit)
"""
import base64, datetime as dt, io, json, os, re, textwrap, urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"

# Colours lifted from brnrocha.com (classic view = dark, warm paper = light).
THEMES = {
    "dark": dict(bg="#25232b", raised="#2f2b36", line="#f4c47738", ink="#f4e5d2", muted="#c9b69c",
                 accent="#e8a66d", ramp=["#34303c", "#6b3a24", "#b4532a", "#e8a66d", "#fcc46e"]),
    "light": dict(bg="#f8ead0", raised="#f3dfbd", line="#7a482647", ink="#3b2418", muted="#6a4a33",
                  accent="#b4532a", ramp=["#ecd6b0", "#f4c477", "#e8a45e", "#b4532a", "#6b3a24"]),
}
FONTS = {"pixel": "Silkscreen", "head": "Bricolage", "body": "Inter"}
VARIABLE = {"head", "body"}  # variable fonts: weight is picked by font-weight


class Svg:
    """Tiny SVG builder that remembers which glyphs each font needs, so the embedded fonts are subset."""

    def __init__(self, w, h):
        self.w, self.h, self.parts, self.used = w, h, [], {k: set() for k in FONTS}

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, font, size, fill, weight=400, anchor="start", spacing=0):
        self.used[font] |= set(s)
        self.add(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
                 f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{spacing}">{escape(s)}</text>')

    def render(self, path):
        faces = "".join(font_face(k, chars) for k, chars in self.used.items() if chars)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
               f'viewBox="0 0 {self.w} {self.h}"><style>{faces}</style>{"".join(self.parts)}</svg>')
        (ASSETS / path).write_text(svg, encoding="utf-8")


def font_face(key, chars):
    font = TTFont(ROOT / "fonts" / f"{FONTS[key]}.woff2")
    opts = subset.Options()
    opts.flavor = "woff2"
    s = subset.Subsetter(opts)
    s.populate(text="".join(chars) + " ")
    s.subset(font)
    buf = io.BytesIO()
    font.flavor = "woff2"
    font.save(buf)
    weight = "100 900" if key in VARIABLE else "400"
    return (f'@font-face{{font-family:{key};font-weight:{weight};'
            f'src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format("woff2")}}')


# ---------- data ----------

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-readme-build"})
    if "api.github.com" in url and os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def parse_calendar(html):
    """GitHub's public contribution calendar HTML -> sorted [(date, count, level)]."""
    days = {m[1]: (m[0], int(m[2])) for m in
            re.findall(r'data-date="([\d-]+)" id="(contribution-day-component-[\d-]+)" data-level="(\d)"', html)}
    counts = {m[0]: 0 if m[1] == "No" else int(m[1].replace(",", "")) for m in
              re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>(No|[\d,]+) contribution', html)}
    if not days:
        raise SystemExit("contribution calendar: no days found, GitHub changed its markup")
    return sorted((d, counts.get(cid, 0), lvl) for cid, (d, lvl) in days.items())


def streaks(days):
    longest = run = 0
    for _, n, _ in days:
        run = run + 1 if n else 0
        longest = max(longest, run)
    current, tail = 0, days[:-1] if days and not days[-1][1] else days  # today may still be empty
    for _, n, _ in reversed(tail):
        if not n:
            break
        current += 1
    return current, longest


# ---------- cards ----------

def hero(p):
    w, h = 880, 300
    s = Svg(w, h)
    img = base64.b64encode((ROOT / "img" / "skyline.webp").read_bytes()).decode()
    s.add('<defs><linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">'
          '<stop offset="0" stop-color="#25232b" stop-opacity="0.15"/>'
          '<stop offset="0.55" stop-color="#25232b" stop-opacity="0.7"/>'
          '<stop offset="1" stop-color="#25232b"/></linearGradient></defs>')
    s.add(f'<image href="data:image/webp;base64,{img}" width="{w}" height="{h}" preserveAspectRatio="xMidYMin slice" '
          'style="image-rendering:pixelated"/>')
    s.add(f'<rect width="{w}" height="{h}" fill="url(#fade)"/>')
    s.text(32, 44, p["name"].upper(), "pixel", 16, "#f4e5d2", spacing=2)
    s.text(32, 170, p["kicker"].upper(), "pixel", 11, "#e8a66d", spacing=2)
    for i, line in enumerate(p["headline"]):
        s.text(32, 218 + i * 48, line, "head", 44, "#f4e5d2", weight=600, spacing=-1)
    s.render("hero.svg")


def badge(label, t, name):
    w = 24 + len(label) * 11
    s = Svg(w, 40)
    s.add(f'<rect x="1" y="1" width="{w - 2}" height="38" fill="{t["raised"]}" stroke="{t["accent"]}" stroke-width="2"/>')
    s.text(w / 2, 25, label.upper(), "pixel", 12, t["ink"], anchor="middle", spacing=1)
    s.render(name)


def stats(days, repos, t, name):
    current, longest = streaks(days)
    items = [(f'{sum(n for _, n, _ in days):,}', "contributions / year"), (str(current), "day streak"),
             (str(longest), "longest streak"), (str(repos), "public repos")]
    w, h = 880, 120
    s = Svg(w, h)
    s.add(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="{t["bg"]}" stroke="{t["line"]}" stroke-width="2"/>')
    col = w / len(items)
    for i, (value, label) in enumerate(items):
        x = col * i + col / 2
        if i:
            s.add(f'<rect x="{col * i}" y="24" width="2" height="{h - 48}" fill="{t["line"]}"/>')
        s.text(x, 64, value, "head", 40, t["accent"] if i == 0 else t["ink"], weight=600, anchor="middle")
        s.text(x, 90, label.upper(), "pixel", 10, t["muted"], anchor="middle", spacing=1)
    s.render(name)


def heatmap(days, t, name):
    cell, gap, x0, y0 = 13, 3, 24, 64
    first = dt.date.fromisoformat(days[0][0])
    pad = (first.weekday() + 1) % 7  # GitHub weeks start on Sunday
    weeks = (pad + len(days) + 6) // 7
    w, h = x0 * 2 + weeks * (cell + gap) - gap, y0 + 7 * (cell + gap) + 16
    s = Svg(w, h)
    s.add(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="{t["bg"]}" stroke="{t["line"]}" stroke-width="2"/>')
    total = sum(n for _, n, _ in days)
    s.text(x0, 32, f"{total:,} contributions in the last year".upper(), "pixel", 12, t["ink"], spacing=1)
    last_month = None
    for i, (d, n, lvl) in enumerate(days):
        col, row = divmod(pad + i, 7)
        x, y = x0 + col * (cell + gap), y0 + row * (cell + gap)
        s.add(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{t["ramp"][lvl]}"><title>{n} on {d}</title></rect>')
        month = d[5:7]
        if row == 0 and month != last_month and col < weeks - 2:
            s.text(x, y0 - 10, dt.date.fromisoformat(d).strftime("%b").upper(), "pixel", 9, t["muted"])
            last_month = month
    s.render(name)


def work_card(job, t, name):
    w, h = 432, 220
    s = Svg(w, h)
    s.add(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="{t["raised"]}" stroke="{t["line"]}" stroke-width="2"/>')
    s.add(f'<rect x="1" y="1" width="6" height="{h - 2}" fill="{t["accent"]}"/>')
    s.text(28, 38, job["kicker"].upper(), "pixel", 10, t["accent"], spacing=1)
    s.text(28, 72, job["title"], "head", 28, t["ink"], weight=600)
    # ponytail: wrap by character count, swap for real glyph-width measuring if a line ever overflows
    for i, line in enumerate(textwrap.wrap(job["text"], 56)[:4]):
        s.text(28, 102 + i * 20, line, "body", 13, t["muted"])
    x = 28
    for tag in job["stack"]:
        cw = 16 + len(tag) * 8
        s.add(f'<rect x="{x}" y="{h - 44}" width="{cw}" height="24" fill="none" stroke="{t["line"]}" stroke-width="2"/>')
        s.text(x + cw / 2, h - 28, tag.upper(), "pixel", 9, t["ink"], anchor="middle")
        x += cw + 8
    s.render(name)


def about_card(p, t, name):
    lines = textwrap.wrap(p["about"], 112)
    w, h = 880, 84 + len(lines) * 22
    s = Svg(w, h)
    s.add(f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" fill="{t["bg"]}" stroke="{t["line"]}" stroke-width="2"/>')
    s.text(28, 40, "> whoami", "pixel", 13, t["accent"], spacing=1)
    for i, line in enumerate(lines):
        s.text(28, 72 + i * 22, line, "body", 14, t["ink"])
    s.render(name)


def label(text, t, name):
    s = Svg(880, 56)
    s.text(0, 38, text.upper(), "pixel", 16, t["ink"], spacing=2)
    s.add(f'<rect x="0" y="46" width="48" height="4" fill="{t["accent"]}"/>')
    s.render(name)


# ---------- README ----------

def pic(stem, alt, width="100%"):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{stem}-dark.svg">'
            f'<img src="assets/{stem}-light.svg" width="{width}" alt="{escape(alt, {chr(34): "&quot;"})}"></picture>')


def readme(p, days, repos):
    total = sum(n for _, n, _ in days)
    current, longest = streaks(days)
    links = "\n".join(f'<a href="{l["url"]}">{pic("badge-" + slug(l["label"]), l["label"], "")}</a>' for l in p["links"])
    work = "\n".join(f'<a href="{j["url"]}">{pic("work-" + j["slug"], j["title"] + ": " + j["text"], "49%")}</a>'
                     for j in p["work"])
    return f"""<a href="https://www.brnrocha.com/"><img src="assets/hero.svg" width="100%" alt="{p['name']}, {p['kicker']}. {' '.join(p['headline'])}"></a>

<p align="center">
{links}
</p>

{pic("about", p["about"])}

{pic("stats", f"{total:,} contributions in the last year, {current}-day current streak, longest streak {longest} days, {repos} public repos.")}

{pic("graph", f"{total:,} contributions in the last year")}

{pic("label-work", "Selected work")}

<p align="center">
{work}
</p>

<p align="center"><sub>Drawn in the brnrocha.com palette · stats redrawn every night by a GitHub Action · <a href="https://www.brnrocha.com/">brnrocha.com</a></sub></p>
"""


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main():
    p = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    days = parse_calendar(get(f"https://github.com/users/{p['user']}/contributions"))
    repos = sum(not r["fork"] for r in json.loads(get(f"https://api.github.com/users/{p['user']}/repos?per_page=100")))
    ASSETS.mkdir(exist_ok=True)
    hero(p)
    for name, t in THEMES.items():
        for l in p["links"]:
            badge(l["label"], t, f'badge-{slug(l["label"])}-{name}.svg')
        about_card(p, t, f"about-{name}.svg")
        stats(days, repos, t, f"stats-{name}.svg")
        heatmap(days, t, f"graph-{name}.svg")
        label("Selected work", t, f"label-work-{name}.svg")
        for j in p["work"]:
            work_card(j, t, f'work-{j["slug"]}-{name}.svg')
    (ROOT / "README.md").write_text(readme(p, days, repos), encoding="utf-8")
    print(f"built {len(list(ASSETS.glob('*.svg')))} svgs, {sum(n for _, n, _ in days)} contributions")


if __name__ == "__main__":
    main()
