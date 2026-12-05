"""Turn real Statz NFL responses into the synthetic fixtures in tests/fixtures/statz/.

Statz's terms don't allow redistributing its data, so the committed fixtures keep only the JSON
structure and keys of real responses. Kept: dates, game ids and labels, team abbreviations/names,
positions, injury statuses and body parts, and which games each player played (null cells).
Invented: player names/slugs, every stat value and sub-value, scores, projections, win chances,
injury notes and headshot URLs. A fixed seed makes the output reproducible.

    python3 -I scripts/synth_statz.py scripts/spike/out tests/fixtures/statz

Real responses come from scripts/spike/statz_spike.py (gitignored, writes to scripts/spike/out/).
"""
import hashlib, json, random, re, sys
from pathlib import Path

SRC, DST = Path(sys.argv[1]), Path(sys.argv[2])
R = random.Random(20261205)

# Invented names for the players the tests use, keyed by hkey(real name) so no real name is listed here.
FIXED = {
    "478ced8f1648": "Rowan Pike",       # HOU QB
    "8ca90b0cef98": "Ezra Hale",        # HOU WR, misses games
    "f51fbab3d456": "Milo Vance",       # HOU WR, plays every game
    "ec653b645956": "Abel Thorne",      # HOU RB
    "8b525f661549": "Cyrus Dunmore",    # HOU RB, part of the window
    "a6d6853f47c0": "Theo Barnett",     # HOU TE
    "421a86e2ffd7": "Jonah Kettering",  # HOU WR, recent games only
    "98517c2c336f": "Lars Okafor",      # HOU WR
    "c1d5726bcc28": "Silas Varga",      # HOU TE
}
FIRST = "Aldo Bram Cael Dax Emeric Fintan Galen Hollis Ivo Jory Keon Lazar Marek Nilo Orrin Pax Quill Remy Soren Tavi Ulric Vito Wynn Xan Yorick Zev Ansel Briar Cosmo Eben Fenn Gideon Hart Idris Jaro Kellan Linus Nash Otis Perrin Rafe Tobin Upton Wilder Yates".split()
LAST = "Ashgrove Bellweather Corbin Elkhart Fairbanks Galloway Hartigan Ingram Jessop Lowell Marlow Northcote Oakley Pemberton Quarrie Redfern Thackery Underhill Whitlock Yardley Zeller Abernethy Blackwood Calloway Delacroix Ellery Farrow Grantham Holloway Ivers Jarrow Kimbrough Larkin Merriman Novak Orwell Prescott Quimby Rowntree Sallow Tremaine Uxley Vickery Westbrook Yarrow".split()
names: dict[str, str] = {}
slugs: dict[str, str] = {}
UTM = "?utm_source=claude&utm_medium=app&utm_campaign=statz-claude"
SYNTH_TEXT = [{"type": "text", "text": "Synthetic fixture: text rendering omitted.", "annotations": None, "meta": None}]


def hkey(real):
    return hashlib.sha256(real.encode()).hexdigest()[:12]


def fake(real):
    if real not in names:
        if hkey(real) in FIXED:
            names[real] = FIXED[hkey(real)]
        else:
            used = set(names.values())
            while (n := f"{R.choice(FIRST)} {R.choice(LAST)}") in used:
                pass
            names[real] = n
    return names[real]


def fake_slug(real_name, real_slug):
    if real_slug not in slugs:
        base = re.sub(r"[^a-z0-9]+", "-", fake(real_name).lower()).strip("-")
        slugs[real_slug] = f"{base}-{len(slugs) + 100}"
    return slugs[real_slug]


def player(row, slug_key="slug"):
    """Rename a row's player in name, slug, url and image."""
    real_slug = row.get(slug_key) or row["url"].split("/players/")[1].split("?")[0]
    s = fake_slug(row["name"], real_slug)
    row["name"] = fake(row["name"])
    if slug_key in row:
        row[slug_key] = s
    row["url"] = f"https://statz.ai/nfl/players/{s}{UTM}"
    if "image" in row:
        row["image"] = f"https://example.com/synthetic-headshots/{s}.png"
    return row


def noise(v):
    """Invented value with the same sign; 0 stays 0 (0 = played, recorded none)."""
    if v == 0:
        return 0
    out = max(1, round(abs(v) * R.uniform(0.4, 1.6)))
    return out if v > 0 else -out


def noise_sub(sub):
    return None if sub is None else re.sub(r"\d+", lambda m: str(noise(int(m.group()))), sub)


def score():
    a, b = R.randint(3, 38), R.randint(3, 38)
    return a, b + (b == a)


def load(name):
    return json.loads((SRC / f"{name}.json").read_text())


def save(name, d):
    if not d["isError"]:
        d["content"] = SYNTH_TEXT
    (DST / f"{name}.json").write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n")


def grid(name):
    d = load(name)
    p = d["structuredContent"]["panels"][0]
    for c in p["columns"]:
        a, b = score()
        c["score"], c["result"] = f"{a}-{b}", "W" if a > b else "L"
    for r in p["rows"]:
        player(r)
        r["cells"] = [None if c is None else {"v": noise(c["v"]), "sub": noise_sub(c["sub"])} for c in r["cells"]]
        vals = [c["v"] for c in r["cells"] if c]
        r["games"], r["avg"] = len(vals), round(sum(vals) / len(vals), 2)
        r["detail"] = f"{r['detail'].split(' · ')[0]} · {len(vals)} games"
    totals = [sum(r["cells"][i]["v"] for r in p["rows"] if r["cells"][i]) for i in range(len(p["columns"]))]
    p["total"]["values"], p["total"]["avg"] = totals, round(sum(totals) / len(totals), 2)
    save(name, d)


def injuries(name):
    d = load(name)
    for p in d["structuredContent"]["panels"]:
        for r in p["rows"]:
            player(r)
            pos = r["detail"].split(" · ")[0]
            r["detail"] = f"{pos} · {r['status']} · {(r.get('body_part') or '').lower()} · Synthetic injury note."
    save(name, d)


def games(name):
    d = load(name)
    for r in d["structuredContent"]["panels"][0]["rows"]:
        h = round(R.uniform(15, 85), 1)
        r["home"]["win_probability"], r["away"]["win_probability"] = h, round(100 - h, 1)
        r["home"]["projected_points"], r["away"]["projected_points"] = round(R.uniform(14, 31), 1), round(R.uniform(14, 31), 1)
        if r["home"]["score"] is not None:
            r["home"]["score"], r["away"]["score"] = score()
        r["value"] = max(h, 100 - h) if r["value"] is not None else None
        a, hm = r["away"]["abbreviation"], r["home"]["abbreviation"]
        r["detail"] = (f"Final: {a} {r['away']['score']}, {hm} {r['home']['score']}" if r["home"]["score"] is not None
                       else f"Statz projected score: {a} {r['away']['projected_points']}, {hm} {r['home']['projected_points']}")
    save(name, d)


def projections(name):
    d = load(name)
    for r in d["structuredContent"]["panels"][0]["rows"]:
        if r.get("slug"):
            player(r)
        r["projected"] = {k: round(v * R.uniform(0.6, 1.4), 1) for k, v in r["projected"].items()}
        r["value"] = round(R.uniform(2, 22), 1)
        r["detail"] = " · ".join(r["detail"].split(" · ")[:2] + ["synthetic projection"])
    save(name, d)


def search(name, out):
    d = load(name)
    for r in d["structuredContent"]["players"]:
        player(r)
    d["structuredContent"]["query"] = d["args"]["query"] = d["structuredContent"]["players"][0]["name"].split()[-1]
    save(out, d)


DST.mkdir(parents=True, exist_ok=True)
for f in sorted(SRC.glob("grid_*.json")):
    if f.stem != "grid_unknown_team":
        grid(f.stem)
for n in ("injuries_hou", "injuries_pit"):
    injuries(n)
for n in ("games_upcoming", "games_week12"):
    games(n)
projections("projections_hou")
search("search_stroud", "search_player")
save("grid_unknown_team", load("grid_unknown_team"))  # error text lists NFL team names only
