"""Builds site/: one page per city with pollen (DWD) and air quality (UBA), plus an index and sitemap.

Only official public data, no personal data, no tracking, stdlib only.
  python build.py                      -> site/
  SITE_URL=https://example.org python build.py   (absolute URLs in sitemap/canonical)
Inputs: data/cities.json (cities with UBA stations), data/regions.json (city -> DWD pollen part region) and
data/bio_zones.json (city -> Biowetter zone), both made from the DWD region maps by tools/assign_regions.py.
Pollen is shown only for cities whose DWD region is marked sure; nothing is guessed.
"""
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import spain
from articles import ARTICLES

TZ = ZoneInfo("Europe/Berlin")
UA = {"User-Agent": "pollen-luft-site/0.2"}
ROOT = Path(__file__).parent
OUT = ROOT / "site"
# Never use CF_PAGES_URL here: it is the temporary per-deployment address, which Cloudflare marks noindex.
# Explicit SITE_URL wins when switching to a custom domain.
SITE_URL = (os.environ.get("SITE_URL") or "https://pollen-luft.pages.dev").rstrip("/")
SITE_NAME = "Pollen & Luft heute"
BASE = os.environ.get("BASE_PATH", "").rstrip("/")   # e.g. /Pole_luft on GitHub Pages

POLLEN = [("Hasel", "Hasel"), ("Erle", "Erle"), ("Esche", "Esche"), ("Birke", "Birke"),
          ("Graeser", "Gräser"), ("Roggen", "Roggen"), ("Beifuss", "Beifuß"), ("Ambrosia", "Ambrosia")]
POLLEN_LEVELS = {"0": ("keine", 0), "0-1": ("keine bis gering", 1), "1": ("gering", 2), "1-2": ("gering bis mittel", 3),
                 "2": ("mittel", 4), "2-3": ("mittel bis hoch", 5), "3": ("hoch", 6)}
AIR_COMPONENTS = {1: "Feinstaub PM₁₀", 9: "Feinstaub PM₂,₅", 5: "Stickstoffdioxid NO₂", 3: "Ozon O₃"}
AIR_INDEX = ["sehr gut", "gut", "mäßig", "schlecht", "sehr schlecht"]
STATION_KIND = {"Verkehr": "an einer viel befahrenen Straße", "Hintergrund": "abseits großer Straßen", "Industrie": "nahe Industrie"}
WD = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def get_json(url, tries=4):
    # The public data services fail now and then for a moment (seen: HTTP 410, timeouts);
    # one such hiccup used to fail the whole build and leave the site stale.
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except (OSError, ValueError) as e:   # URLError/HTTPError/timeout are OSError; bad JSON is ValueError
            if i == tries - 1:
                raise
            print(f"retry {i + 1} after {type(e).__name__}: {url[:80]}", file=sys.stderr)
            time.sleep(5 * (i + 1))


def slugify(text):
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def load_pollen():
    d = get_json("https://opendata.dwd.de/climate_environment/health/alerts/s31fg.json")
    parts = {}
    for c in d["content"]:
        rows = [(label, [c["Pollen"].get(key, {}).get(day) for day in ("today", "tomorrow", "dayafter_to")])
                for key, label in POLLEN]
        name = c["region_name"] + (f', {c["partregion_name"]}' if c["partregion_name"] else "")
        parts[(c["region_id"], c["partregion_id"])] = {"region": name, "rows": rows}
    return d.get("last_update"), parts


DWD = "https://opendata.dwd.de/climate_environment/health/alerts/"
# City -> Biowetter zone and pollen region come from the DWD region maps (tools/assign_regions.py -> data/bio_zones.json,
# data/regions.json); places within 5 km of a region border get no forecast rather than a guess.
GT_SLOTS = {"today": ("today_09MEZ", "today_15MEZ", "today_21MEZ"),
            "tomorrow": ("tomorrow_03MEZ", "tomorrow_09MEZ", "tomorrow_15MEZ", "tomorrow_21MEZ"),
            "dayafter_to": ("dayafter_to_03MEZ", "dayafter_to_09MEZ", "dayafter_to_15MEZ", "dayafter_to_21MEZ")}
BIO_SHORT = {"Wettereinfluss auf das allgemeine Befinden": "Allgemeines Befinden",
             "Wettereinfluss auf Herz- und Kreislaufgeschehen (hypotone Form)": "Kreislauf bei niedrigem Blutdruck",
             "Wettereinfluss auf Herz- und Kreislaufgeschehen (hypertone Form)": "Herz und Kreislauf bei hohem Blutdruck",
             "Wettereinfluss auf entzündliche rheumatische Beschwerden": "Entzündliches Rheuma",
             "Wettereinfluss auf degenerative rheumatische Beschwerden": "Gelenkverschleiß (Arthrose)",
             "Wettereinfluss auf Asthma": "Asthma", "Thermische Belastung": "Wärme- oder Kältebelastung"}
BIO_SUB = {"Kopfschmerz- bzw. Migräneanfälligkeit": "Kopfschmerz und Migräne", "Schlafqualität": "Schlaf"}
UV_LEVELS = [(2, "niedrig", 1), (5, "mäßig", 2), (7, "hoch", 4), (10, "sehr hoch", 5), (99, "extrem", 6)]


def bio_step(value):
    v = (value or "").lower()
    for words, step in ((("extrem",), 6), (("hoch", "hohe", "stark"), 5), (("mäßig", "mittel"), 3), (("gering", "schwach"), 2), (("kein",), 0)):
        if any(w in v for w in words):
            return step
    return None


def load_bio():
    d = get_json(DWD + "biowetter.json")
    zones = {}
    for z in d["zone"]:
        rows = {}
        for slot in ("today_afternoon", "tomorrow_morning", "tomorrow_afternoon", "dayafter_to_morning", "dayafter_to_afternoon"):
            for e in z.get(slot, {}).get("effect", []):
                items = [(BIO_SHORT.get(e["name"]), e.get("value"))]
                items += [(BIO_SUB.get(s["name"]), s.get("value")) for s in e.get("subeffect", [])]
                for label, value in items:
                    if label:
                        rows.setdefault(label, {})[slot] = value
        zones[z["name"]] = rows
    return d.get("last_update"), zones


def load_uv():
    d = get_json(DWD + "uvi.json")
    return {c["city"]: c["forecast"] for c in d["content"]}


def load_gt():
    """Thermischer Gefahrenindex: health risk from felt temperature (heat or cold), per city, several times a day."""
    d = get_json(DWD + "gt.json")
    return {c["city"]: c["forecast"] for c in d["content"]}, d.get("last_update")


AIR_FRESH, AIR_KEEP = timedelta(hours=6), timedelta(days=4)   # older than 6 h is not "now"; after 4 days the station counts as closed
MIN_CITIES = 150   # normal: about 300. Fewer means a data service is down: keep the site that is online


def load_air():
    now = datetime.now(TZ)
    url = ("https://luftdaten.umweltbundesamt.de/api/air-data/v3/airquality/json"
           f"?date_from={(now - timedelta(days=4)).date()}&date_to={now.date()}&time_from=1&time_to=24&lang=de")
    latest = {}
    for sid, hours in get_json(url).get("data", {}).items():
        if not hours:
            continue
        rec = hours[sorted(hours)[-1]]
        end = datetime.fromisoformat(rec[0]).replace(tzinfo=TZ)
        if now - end > AIR_KEEP:
            continue
        latest[int(sid)] = {"stale": now - end > AIR_FRESH, "time": rec[0], "index": rec[1], "incomplete": bool(rec[2]),
                            "parts": [(AIR_COMPONENTS[c[0]], c[1], c[2]) for c in rec[3:] if c[0] in AIR_COMPONENTS]}
    return latest


def air_class(i):
    return AIR_INDEX[i] if isinstance(i, int) and 0 <= i < len(AIR_INDEX) else "keine Angabe"


def pollen_cell(value):
    if value not in POLLEN_LEVELS:
        return '<td class="na">keine Angabe</td>'
    text, step = POLLEN_LEVELS[value]
    return f'<td><span class="lvl p{step}">{html.escape(text)}</span></td>'


CSS = """:root{--bg:#fbfaf7;--fg:#1f2421;--muted:#5d6661;--card:#fff;--line:#e3e0d8;
--p0:#e9efe9;--p1:#dcebd3;--p2:#f3e9b5;--p3:#f6d78f;--p4:#f2b872;--p5:#e8925a;--p6:#d4664a;
--a0:#cde9d6;--a1:#dcebc4;--a2:#f3e3a6;--a3:#f0b483;--a4:#e08a8a}
@media (prefers-color-scheme:dark){:root{--bg:#151816;--fg:#e8ebe7;--muted:#9aa39d;--card:#1d211f;--line:#2e3430;
--p0:#28302a;--p1:#2f4130;--p2:#4d4627;--p3:#5a4a24;--p4:#663f22;--p5:#6e3420;--p6:#7a2b20;
--a0:#244232;--a1:#344428;--a2:#4f4524;--a3:#5d3a22;--a4:#5e2a2a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:760px;margin:0 auto;padding:24px 16px 48px}h1{font-size:1.6rem;margin:0 0 4px}
h2{font-size:1.15rem;margin:0 0 12px}.sub{color:var(--muted);margin:0 0 24px}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}
table{width:100%;border-collapse:collapse}th,td{padding:6px 4px;text-align:left;border-top:1px solid var(--line);vertical-align:middle}
thead th{border-top:0;font-weight:600}small{color:var(--muted);font-weight:400}tbody th{font-weight:500}
.lvl{display:inline-block;padding:2px 8px;border-radius:999px;font-size:.85rem;white-space:nowrap}
.p0{background:var(--p0)}.p1{background:var(--p1)}.p2{background:var(--p2)}.p3{background:var(--p3)}.p4{background:var(--p4)}.p5{background:var(--p5)}.p6{background:var(--p6)}
.a0{background:var(--a0)}.a1{background:var(--a1)}.a2{background:var(--a2)}.a3{background:var(--a3)}.a4{background:var(--a4)}
.na{color:var(--muted);font-size:.85rem}.big .lvl{font-size:1.2rem;padding:4px 14px}.meta{color:var(--muted);font-size:.9rem}
.parts{list-style:none;padding:0;margin:0}.parts li{display:grid;grid-template-columns:1fr auto auto;gap:12px;padding:6px 0;border-top:1px solid var(--line);align-items:center}
.cities{columns:2 180px;padding:0;list-style:none;margin:0}.cities li{padding:2px 0}
footer{color:var(--muted);font-size:.85rem}a{color:inherit}nav{margin-bottom:16px;font-size:.9rem}
.cal th,.cal td{text-align:center;padding:4px 2px;font-size:.85rem}.cal tbody th{text-align:left}.cal .lvl{padding:0 6px}
@media (max-width:480px){th,td{padding:6px 2px}.lvl{font-size:.75rem;padding:2px 6px;white-space:normal}}"""

FOOTER = """<footer><p>Quellen: <a href="https://opendata.dwd.de/climate_environment/health/alerts/">DWD Pollenflug-Gefahrenindex, Biowetter, UV-Gefahrenindex und Thermischer Gefahrenindex</a>,
<a href="https://www.umweltbundesamt.de/daten/luft/luftdaten">Umweltbundesamt Luftdaten</a>.
Keine medizinische Beratung. Diese Website verwendet selbst kein Besuchertracking und setzt keine Cookies. Beim Hosting können technisch erforderliche Verbindungsdaten verarbeitet werden.</p></footer>"""


def page(title, description, path, body, lang="de", footer=None):
    canonical = f'<link rel="canonical" href="{SITE_URL}{path}">' if SITE_URL else ""
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>'
            f'<meta name="description" content="{html.escape(description)}">{canonical}<style>{CSS}</style></head>'
            f'<body><main>{body}{footer or FOOTER}</main></body></html>')


def bio_cell(values):
    vals = [v for v in values if v]
    if not vals:
        return '<td class="na">keine Angabe</td>'
    worst = max(vals, key=lambda v: bio_step(v) if bio_step(v) is not None else -1)
    step = bio_step(worst)
    return f'<td><span class="lvl p{step if step is not None else 0}">{html.escape(worst)}</span></td>'


def uv_cell(value):
    if not isinstance(value, (int, float)):
        return '<td class="na">keine Angabe</td>'
    text, step = next((t, s) for limit, t, s in UV_LEVELS if value <= limit)
    return f'<td><span class="lvl p{step if value > 0 else 0}">{value:g} · {text}</span></td>'


def bio_section(name, bio, head):
    zone, rows, updated = bio
    order = list(BIO_SUB.values()) + list(BIO_SHORT.values())
    body = "".join(f'<tr><th scope="row">{html.escape(label)}</th>{bio_cell([r.get("today_afternoon")])}'
                   f'{bio_cell([r.get("tomorrow_morning"), r.get("tomorrow_afternoon")])}'
                   f'{bio_cell([r.get("dayafter_to_morning"), r.get("dayafter_to_afternoon")])}</tr>'
                   for label in order if (r := rows.get(label)))
    return (f'<section><h2>Biowetter</h2><table><thead><tr><th>Wettereinfluss auf</th>{head}</tr></thead><tbody>{body}</tbody></table>'
            f'<p class="meta">Deutscher Wetterdienst, Biowetter-Vorhersage für die Region {html.escape(zone)}, Stand {html.escape(str(updated))}. '
            f'Heute = Nachmittag; morgen und übermorgen = der ungünstigere Tagesteil. Das ist eine Einschätzung des Wetterdienstes, '
            f'wie das Wetter wetterfühlige Menschen belasten kann. Wie stark solche Wettereinflüsse wirken, ist wissenschaftlich '
            f'nicht eindeutig belegt. Keine medizinische Beratung. '
            f'<a href="{BASE}/biowetter/">Was die Forschung zum Biowetter sagt</a></p></section>')


def uv_section(uv, head):
    cells = "".join(uv_cell(uv.get(k)) for k in ("today", "tomorrow", "dayafter_to"))
    return (f'<section><h2>UV-Index</h2><table><thead><tr><th></th>{head}</tr></thead><tbody><tr><th scope="row">UV-Index (Tageshöchstwert)</th>'
            f'{cells}</tr></tbody></table><p class="meta">Deutscher Wetterdienst, UV-Gefahrenindex: höchste zu erwartende UV-Strahlung des Tages an diesem Ort. '
            f'Ab UV-Index 3 wird Sonnenschutz empfohlen.</p></section>')


def gt_section(gt, head):
    fc, updated = gt
    cells = "".join(bio_cell([fc.get(s) for s in slots]) for slots in GT_SLOTS.values())
    return (f'<section><h2>Wärme- und Kältebelastung</h2><table><thead><tr><th></th>{head}</tr></thead><tbody><tr>'
            f'<th scope="row">Gesundheitliche Belastung</th>{cells}</tr></tbody></table>'
            f'<p class="meta">Deutscher Wetterdienst, Thermischer Gefahrenindex für diesen Ort, Stand {html.escape(str(updated or ""))[:16].replace("T", " ")}. '
            f'Er beruht auf der gefühlten Temperatur und gilt für Hitze wie für Kälte; gezeigt ist der ungünstigste Wert des Tages. '
            f'Bei Hitze sind vor allem ältere Menschen, Kleinkinder und chronisch Kranke gefährdet.</p></section>')


def summary(name, pol, air, now, bio=None, uv=None, gt=None):
    """One plain sentence per topic for today, built only from the data shown below it."""
    parts = []
    if pol:
        active = [(n, vals[0]) for n, vals in pol["rows"] if vals[0] in POLLEN_LEVELS and POLLEN_LEVELS[vals[0]][1] > 0]
        parts.append("Pollenflug: " + (", ".join(f"{n} {POLLEN_LEVELS[v][0]}" for n, v in active) if active
                                       else "derzeit keine Belastung") + ".")
    if bio:
        rows = bio[1]
        hits = [label for label in list(BIO_SUB.values()) + list(BIO_SHORT.values())
                if (bio_step((rows.get(label) or {}).get("today_afternoon")) or 0) > 0]
        parts.append("Biowetter: " + (("Belastung möglich für " + ", ".join(hits)) if hits
                                      else "kein besonderer Wettereinfluss erwartet") + ".")
    if uv and isinstance(uv.get("today"), (int, float)):
        v = uv["today"]
        parts.append(f"UV-Index heute höchstens {v:g} ({next(t for limit, t, _ in UV_LEVELS if v <= limit)}).")
    if gt:
        vals = [gt[0].get(s) for s in GT_SLOTS["today"] if gt[0].get(s)]
        if vals:
            worst = max(vals, key=lambda v: bio_step(v) or 0)
            parts.append("Wärme- oder Kältebelastung: " + ("keine" if not bio_step(worst) else worst) + ".")
    if air:
        s, a = air[0]
        txt = f"Luftqualität: {air_class(a['index'])} (Station {s['name']})"
        others = [f"{s2['name']} {air_class(a2['index'])}" for s2, a2 in air[1:]]
        parts.append(txt + (", weitere Stationen: " + ", ".join(others) if others else "") + ".")
    return f"Heute in {name} ({WD[now.weekday()]} {now:%d.%m.}): " + " ".join(parts)


def city_page(city, pol, pollen_updated, air, now, bio=None, uv=None, gt=None):
    name = city["name"]
    old = [x for x in air if x[1]["stale"]]
    air = [x for x in air if not x[1]["stale"]]
    days = [now.date() + timedelta(days=i) for i in range(3)]
    head = "".join(f"<th>{['Heute', 'Morgen', 'Übermorgen'][i]}<br><small>{WD[d.weekday()]} {d:%d.%m.}</small></th>"
                   for i, d in enumerate(days))
    # only promise what the page really shows
    topics = [t for t, on in (("Pollenflug", pol), ("Biowetter", bio)) if on]
    topic = (", ".join(topics) + " und Luftqualität") if topics else "Luftqualität"
    if pol:   # lead with the wording people type: "pollenflug leipzig heute", "... morgen" (Google suggestions, 2026-12-21)
        rest = ("Biowetter und Luftqualität" if bio else "Luftqualität")
        heading = f"Pollenflug {name} heute und morgen"
        title, h1 = f"{heading}: {rest}", f"{html.escape(heading)}<br><small>{rest}</small>"
    else:
        title, h1 = f"{topic} heute in {name}", f"{topic} in {html.escape(name)}"
    body = [f'<nav><a href="{BASE}/">Alle Städte</a></nav><h1>{h1}</h1>',
            f'<p class="sub">Amtliche Daten, automatisch aktualisiert. Stand: {now:%d.%m.%Y, %H:%M} Uhr.</p>']
    today = summary(name, pol, air, now, bio, uv, gt)
    body.append(f'<p>{html.escape(today)}</p>')
    if pol:
        rows = "".join(f'<tr><th scope="row">{html.escape(n)}</th>{"".join(pollen_cell(v) for v in vals)}</tr>'
                       for n, vals in pol["rows"])
        body.append(f'<section><h2>Pollenflug-Vorhersage</h2><table><thead><tr><th>Pollen</th>{head}</tr></thead>'
                    f'<tbody>{rows}</tbody></table><p class="meta">Deutscher Wetterdienst, Region {html.escape(pol["region"])}. '
                    f'Vorhersage vom {html.escape(str(pollen_updated))}. Die Stufen beschreiben die Pollenmenge in der Luft, '
                    f'nicht wie stark jemand reagiert. <a href="{BASE}/pollenflugkalender/">Pollenflugkalender: wann welche Pollen fliegen</a></p></section>')
    if bio:
        body.append(bio_section(name, bio, head))
    if uv:
        body.append(uv_section(uv, head))
    if gt:
        body.append(gt_section(gt, head))
    if air:
        st, a = air[0][0]["name"], air[0][1]
        parts = "".join(f'<li><span>{html.escape(n)}</span><span>{v} µg/m³</span><span class="lvl a{i}">{air_class(i)}</span></li>'
                        for n, v, i in a["parts"])
        t = a["time"]
        body.append(f'<section><h2>Luftqualität jetzt</h2><p class="big"><span class="lvl a{a["index"]}">{air_class(a["index"])}</span></p>'
                    f'<p class="meta">Messstation {html.escape(st)}, Stunde bis {t[11:16]} Uhr am {t[8:10]}.{t[5:7]}.'
                    f'{" (noch nicht alle Werte gemeldet)" if a["incomplete"] else ""}</p><ul class="parts">{parts}</ul>'
                    f'<p class="meta">Umweltbundesamt, Luftqualitätsindex (fünf Stufen von „sehr gut“ bis „sehr schlecht“). '
                    f'Die Gesamtstufe richtet sich nach dem schlechtesten gemessenen Stoff.</p></section>')
    elif old:   # the agency delivers nothing new: say so, never call old values "jetzt"
        s, a = max(old, key=lambda x: x[1]["time"])
        t = a["time"]
        parts = "".join(f'<li><span>{html.escape(n)}</span><span>{v} µg/m³</span><span></span></li>' for n, v, _ in a["parts"])
        body.append(f'<section><h2>Luftqualität: derzeit keine aktuellen Werte</h2><p>Das Umweltbundesamt hat für {html.escape(name)} seit Stunden keine neuen '
                    f'Messwerte veröffentlicht. Zuletzt gemeldet: Station {html.escape(s["name"])}, Stunde bis {t[11:16]} Uhr am {t[8:10]}.{t[5:7]}.</p>'
                    f'<ul class="parts">{parts}</ul><p class="meta">Sobald neue Werte vorliegen, erscheinen sie hier automatisch.</p></section>')
    if len(air) > 1:   # several stations: show the difference between busy roads and quieter areas
        rows = "".join(f'<tr><th scope="row">{html.escape(s["name"])}</th><td>{html.escape(STATION_KIND.get(s.get("type"), "Messstation"))}</td>'
                       f'<td><span class="lvl a{a["index"]}">{air_class(a["index"])}</span></td>'
                       f'<td>{next((f"{v} µg/m³" for n, v, _ in a["parts"] if "NO₂" in n), "–")}</td></tr>'
                       for s, a in air)
        body.append(f'<section><h2>Alle Messstationen in {html.escape(name)}</h2><table><thead><tr><th>Station</th><th>Lage</th>'
                    f'<th>Luft</th><th>NO₂</th></tr></thead><tbody>{rows}</tbody></table>'
                    f'<p class="meta">Stickstoffdioxid (NO₂) kommt vor allem aus dem Straßenverkehr: an viel befahrenen Straßen ist er meist '
                    f'deutlich höher als in ruhigeren Lagen. Letzte gemeldete Stunde je Station.</p></section>')
    desc = today if len(today) <= 300 else today[:297].rsplit(" ", 1)[0] + " …"   # search snippet = today's summary
    return page(title, desc, f"/{city['slug']}/", "".join(body))


def pollen_overview(parts, updated, built, regions, now):
    """Start page: today's DWD pollen level for every region (one row each), with links to a few cities in it."""
    short = {"0": "", "0-1": "0–1", "1": "1", "1-2": "1–2", "2": "2", "2-3": "2–3", "3": "3"}
    in_region = {}
    for c in sorted(built, key=lambda c: -len(c["stations"])):   # more stations ~ bigger city first
        r = regions.get(f'{c["state"]}|{c["name"]}')
        if r and r.get("sure"):
            in_region.setdefault((r["region_id"], r["partregion_id"]), []).append(c)
    head = "".join(f"<th>{label}</th>" for _, label in POLLEN)
    rows, flying = "", {}
    for key in sorted(parts):
        p = parts[key]
        cells = ""
        for label, vals in p["rows"]:
            v = vals[0]
            if v in POLLEN_LEVELS and POLLEN_LEVELS[v][1] > 0:
                flying[label] = flying.get(label, 0) + 1
                cells += f'<td><span class="lvl p{POLLEN_LEVELS[v][1]}" title="{POLLEN_LEVELS[v][0]}">{short[v]}</span></td>'
            else:
                cells += '<td>·</td>' if v in POLLEN_LEVELS else '<td class="na">?</td>'
        links = ", ".join(f'<a href="{BASE}/{c["slug"]}/">{html.escape(c["name"])}</a>' for c in in_region.get(key, [])[:3])
        region = p["region"]
        a, _, b = region.partition(", ")
        if b and a.split(" und ")[0] in b:   # "SH und HH, Geest,Schleswig-Holstein und Hamburg" -> part name only
            region = re.sub(r",\s*", ", ", b)
        rows += (f'<tr><th scope="row">{html.escape(region)}'
                 + (f'<br><small>{links}</small>' if links else "") + f'</th>{cells}</tr>')
    n = len(parts)
    if flying:
        lead = "Heute fliegen: " + ", ".join(f"{k} in {v} von {n} Regionen" for k, v in flying.items()) + "."
    else:
        lead = f"Heute ist in keiner der {n} Regionen Pollenflug vorhergesagt."
    return (f'<section><h2>Pollenflug heute, {WD[now.weekday()]} {now:%d.%m.%Y}</h2><p>{lead}</p>'
            f'<div style="overflow-x:auto"><table class="cal"><thead><tr><th>Region</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'<p class="meta">Deutscher Wetterdienst, Pollenflug-Gefahrenindex, Vorhersage vom {html.escape(str(updated))}. '
            f'Stufen: · keine, 0–1 keine bis gering, 1 gering, 1–2 gering bis mittel, 2 mittel, 2–3 mittel bis hoch, 3 hoch. '
            f'Morgen und übermorgen stehen auf den Seiten der Orte. '
            f'<a href="{BASE}/pollenflugkalender/">Pollenflugkalender: wann welche Pollen fliegen</a></p></section>')


def main():
    now = datetime.now(TZ)
    cities = json.loads((ROOT / "data" / "cities.json").read_text(encoding="utf-8"))
    regions_file = ROOT / "data" / "regions.json"
    regions = json.loads(regions_file.read_text(encoding="utf-8")) if regions_file.exists() else {}
    pollen_updated, pollen_parts = load_pollen()
    air = load_air()
    try:   # extras: if the DWD file is down, build the pages without them rather than leave the whole site stale
        bio_updated, bio_zones = load_bio()
    except Exception as e:
        print(f"warning: no Biowetter ({type(e).__name__})", file=sys.stderr)
        bio_updated, bio_zones = None, {}
    try:
        uv_by_city = load_uv()
    except Exception as e:
        print(f"warning: no UV index ({type(e).__name__})", file=sys.stderr)
        uv_by_city = {}
    try:
        gt_by_city, gt_updated = load_gt()
    except Exception as e:
        print(f"warning: no thermal index ({type(e).__name__})", file=sys.stderr)
        gt_by_city, gt_updated = {}, None
    zones_file = ROOT / "data" / "bio_zones.json"
    city_zone = json.loads(zones_file.read_text(encoding="utf-8")) if zones_file.exists() else {}

    names = {}
    for c in cities:
        names.setdefault(c["name"], []).append(c)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()

    built, used = [], set()
    for c in cities:
        slug = slugify(c["name"] if len(names[c["name"]]) == 1 else f'{c["name"]}-{c["state"]}')
        n = 2
        while slug in used:   # e.g. "Rostock-Warnemünde" and "Rostock Warnemünde"
            slug, n = f"{slug.rsplit('-', 1)[0] if n > 2 else slug}-{n}", n + 1
        used.add(slug)
        c["slug"] = slug
        reg = regions.get(f'{c["state"]}|{c["name"]}')
        pol = pollen_parts.get((reg["region_id"], reg["partregion_id"])) if reg and reg.get("sure") else None
        st_air = [(s, air[s["id"]]) for s in c["stations"] if s["id"] in air]
        if not st_air:
            continue   # pollen alone is the same for a whole region: no near-duplicate pages
        cz = city_zone.get(f'{c["state"]}|{c["name"]}')
        zone = cz["zone"] if cz and cz["sure"] and cz["zone"] in bio_zones else None
        bio = (zone, bio_zones[zone], bio_updated) if zone else None
        # UV and thermal index only where DWD forecasts for exactly this place (no nearest-station guess)
        uv = uv_by_city.get(c["name"]) if len(names[c["name"]]) == 1 else None
        gt = (gt_by_city[c["name"]], gt_updated) if len(names[c["name"]]) == 1 and c["name"] in gt_by_city else None
        c["extras"] = (bool(bio), bool(uv), bool(gt), bool(pol))
        (OUT / c["slug"]).mkdir()
        (OUT / c["slug"] / "index.html").write_text(city_page(c, pol, pollen_updated, st_air, now, bio, uv, gt), encoding="utf-8")
        built.append(c)

    if len(built) < MIN_CITIES:   # exit code 1 = Cloudflare keeps the last good version online
        print(f"error: only {len(built)} city pages, not publishing", file=sys.stderr)
        return 1
    by_state = {}
    for c in built:
        by_state.setdefault(c["state_name"], []).append(c)
    lists = "".join(f'<section><h2>{html.escape(s)}</h2><ul class="cities">'
                    + "".join(f'<li><a href="{BASE}/{c["slug"]}/">{html.escape(c["name"])}</a></li>' for c in sorted(cs, key=lambda c: c["name"]))
                    + "</ul></section>" for s, cs in sorted(by_state.items()))
    index = (f'<h1>Pollenflug heute in Deutschland</h1><p class="sub">Pollenflug-Vorhersage für alle Regionen und Luftqualität für '
             f'{len(built)} Orte, aus den offenen Daten des Deutschen Wetterdienstes und des Umweltbundesamts. '
             f'Stand: {now:%d.%m.%Y, %H:%M} Uhr.</p>{pollen_overview(pollen_parts, pollen_updated, built, regions, now)}'
             f'<h2 style="margin-top:24px">Orte nach Bundesland</h2>{lists}'
             + '<section><h2>Hintergrund</h2><ul>'
             + "".join(f'<li><a href="{BASE}/{s}/">{html.escape(t)}</a></li>' for s, (t, _, _) in ARTICLES.items())
             + f'</ul></section><p class="meta"><a href="{BASE}/es/" lang="es">Calidad del aire y polen en España</a></p>')
    (OUT / "index.html").write_text(page(f"Pollenflug heute: Vorhersage für ganz Deutschland | {SITE_NAME}",
                                         "Pollenflug heute, morgen und übermorgen für alle Regionen Deutschlands (Deutscher Wetterdienst), "
                                         "dazu aktuelle Luftqualität für Ihren Ort. Amtliche Daten, automatisch aktualisiert.", "/", index),
                                    encoding="utf-8")
    # Without 404.html Cloudflare Pages answers every unknown address with the start page and status 200 ("soft 404").
    (OUT / "404.html").write_text(page("Seite nicht gefunden", "Diese Seite gibt es nicht.", "/404.html",
                                       f'<h1>Seite nicht gefunden</h1><p class="sub">Diese Adresse gibt es auf Pollen &amp; Luft heute nicht '
                                       f'(mehr).</p><p><a href="{BASE}/">Zur Übersicht aller Städte</a></p>').replace(
                                           '<head>', '<head><meta name="robots" content="noindex">', 1).replace(
                                           f'<link rel="canonical" href="{SITE_URL}/404.html">', ''), encoding="utf-8")
    for slug, (a_title, a_desc, a_body) in ARTICLES.items():   # hand-written explainer pages
        (OUT / slug).mkdir()
        (OUT / slug / "index.html").write_text(page(a_title, a_desc, f"/{slug}/", a_body.replace("{base}", BASE)), encoding="utf-8")
    try:   # the Spanish section must never cost the German pages
        es_paths = spain.build(ROOT, OUT, now, BASE, page, UA)
    except Exception as e:
        print(f"warning: no Spanish section ({type(e).__name__}: {e})", file=sys.stderr)
        shutil.rmtree(OUT / "es", ignore_errors=True)
        es_paths = []
    static = ROOT / "static"   # e.g. the Google Search Console verification file
    if static.exists():
        for f in static.iterdir():
            if f.is_file():
                shutil.copy(f, OUT / f.name)
    if "pole-luft.pages.dev" in os.environ.get("CF_PAGES_URL", ""):   # old project: send everybody to the new address
        (OUT / "_redirects").write_text(f"/* {SITE_URL}/:splat 301\n", encoding="utf-8")
    if SITE_URL:
        urls = [f"{SITE_URL}/"] + [f"{SITE_URL}/{c['slug']}/" for c in built] + [f"{SITE_URL}/{s}/" for s in ARTICLES] + [SITE_URL + p for p in es_paths]
        (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                         + "".join(f"<url><loc>{u}</loc><lastmod>{now.isoformat(timespec='minutes')}</lastmod></url>" for u in urls)
                                         + "</urlset>", encoding="utf-8")
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    with_pollen = sum(1 for c in built if regions.get(f'{c["state"]}|{c["name"]}', {}).get("sure"))
    n_bio = sum(1 for c in built if c["extras"][0])
    n_uv = sum(1 for c in built if c["extras"][1])
    n_gt = sum(1 for c in built if c["extras"][2])
    print(f"ok: {len(built)} city pages ({with_pollen} with pollen, {n_bio} with Biowetter, {n_uv} with UV, {n_gt} with heat/cold), {sum(not a['stale'] for a in air.values())} of {len(air)} stations with current air data, pollen {pollen_updated}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
