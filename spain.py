"""Spanish section of the site (/es/): one page per town with measured air quality and, where counted, pollen.

Inputs: archive/es/latest.json (daily means and pollen counts, made by tools/archive_es.py), the hourly air index of MITECO,
data/es_towns.json (INE town code -> name, Wikidata, CC0; Catalan and Galician names there, they are the official ones). The first five digits of a station code are the town code.
Shown is only what was measured or officially published; nothing is guessed, no pollen levels are invented (grains only).
"""
import csv
import html
import io
import json
import re
import unicodedata
import urllib.request
from datetime import date, datetime, timedelta

ICA_URL = "https://ica.miteco.es/datos/ica-ultima-hora.csv"
LEVELS = {1: ("buena", 0), 2: ("razonablemente buena", 1), 3: ("regular", 2), 4: ("desfavorable", 3), 5: ("muy desfavorable", 4), 6: ("extremadamente desfavorable", 4)}
KIND = {"trafico": "junto a tráfico intenso", "fondo": "lejos de focos directos", "industrial": "cerca de industria"}
DUE = {"O3": "ozono", "NO2": "dióxido de nitrógeno", "PM2.5": "partículas finas PM₂,₅", "PM10": "partículas PM₁₀", "SO2": "dióxido de azufre"}
VALUES = [("pm25", "PM₂,₅", 15), ("pm10", "PM₁₀", 45), ("no2", "NO₂", 25), ("o3_max8h", "Ozono", 100)]   # WHO 2021 day values; ozone: 8 hours
PLANTS = {"cypress": "Cupresáceas (arizónicas, cipreses)", "plane tree": "Plátano de sombra", "grass": "Gramíneas", "olive": "Olivo", "nettle and pellitory": "Urticáceas (ortiga, parietaria)",
          "birch": "Abedul", "alder": "Aliso", "hazel": "Avellano", "ash": "Fresno", "oak": "Quercus (encina, roble)", "pine": "Pináceas", "poplar": "Chopo", "elm": "Olmo", "plantain": "Llantén",
          "goosefoot": "Quenopodiáceas y amarantáceas", "mugwort": "Artemisa"}
PROVINCES = dict(zip([f"{i:02d}" for i in range(1, 53)], """Álava|Albacete|Alicante|Almería|Ávila|Badajoz|Islas Baleares|Barcelona|Burgos|Cáceres|Cádiz|Castellón|Ciudad Real|Córdoba|A Coruña|Cuenca|Girona|Granada|Guadalajara|Gipuzkoa|Huelva|Huesca|Jaén|León|Lleida|La Rioja|Lugo|Madrid|Málaga|Murcia|Navarra|Ourense|Asturias|Palencia|Las Palmas|Pontevedra|Salamanca|Santa Cruz de Tenerife|Cantabria|Segovia|Sevilla|Soria|Tarragona|Teruel|Toledo|Valencia|Valladolid|Bizkaia|Zamora|Zaragoza|Ceuta|Melilla""".split("|")))
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
AIR_DAYS, POLLEN_DAYS = 4, 7
FOOTER = """<footer><p>Fuentes: <a href="https://www.eea.europa.eu/en/analysis/maps-and-charts/up-to-date-air-quality-data">Agencia Europea de Medio Ambiente (AEMA)</a>, CC BY 4.0;
<a href="https://ica.miteco.es/">Índice Nacional de Calidad del Aire (ICA), MITECO</a>; <a href="https://datos.comunidad.madrid/">Comunidad de Madrid, Red Palinocam</a>, CC BY 4.0;
<a href="https://opendata.euskadi.eus/">Open Data Euskadi</a>, CC BY 4.0. Medias diarias calculadas por esta web. Datos provisionales, sin validar.
No es consejo médico. Esta web no rastrea a sus visitantes ni usa cookies propias. El alojamiento puede tratar datos de conexión técnicamente necesarios. <a href="{base}/">Deutsche Version</a></p></footer>"""
E = html.escape


def slug(text):
    t = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} de {MONTHS[d.month - 1]}"


def number(v):
    return f"{v:.0f}" if v >= 10 or v == int(v) else f"{v:.1f}".replace(".", ",")


def nice(name):
    small = {"De", "Del", "La", "Las", "Los", "El", "Y", "I", "Els", "Les", "Da", "Do", "Dos"}
    words = name.title().replace("'S ", "'s ").split(" ")
    text = " ".join(w.lower() if i and w in small else w for i, w in enumerate(words))
    return re.sub(r"\b(Juan Carlos|Felipe|Alfonso|Alcudia) ([IVXivx]+)\b", lambda m: m[1] + " " + m[2].upper(), text).replace("Mendez Alvaro", "Méndez Álvaro")


def load_index(now, ua):
    """{station: (level 1..6, all pollutants reported?, main pollutant)}; empty if the file is older than six hours."""
    with urllib.request.urlopen(urllib.request.Request(ICA_URL, headers=ua), timeout=40) as r:
        rows = list(csv.DictReader(io.StringIO(r.read().decode("utf-8-sig"))))
    out = {}
    for x in rows:   # a station can have a second, empty row; 10..60 = level 1..6 with some pollutants missing; 0 = no data
        v = int(x["indice"] or 0)
        level, full = (v, True) if v < 10 else (v // 10, False)
        if level in LEVELS and abs(now.replace(tzinfo=None) - datetime.fromisoformat(x["fecha"])) <= timedelta(hours=6):
            out[x["cod_estacion"].zfill(8)] = (level, full, x["debido_a"])
    return out


def level_span(level, extra=""):
    return f'<span class="lvl a{LEVELS[level][1]}">{LEVELS[level][0]}{extra}</span>'


def town_page(t, now, base, page):
    name, live, days, pollen = t["name"], t["live"], t["days"], t["pollen"]
    parts = []
    if live:
        worst = max(live, key=lambda x: x[1][0])
        least = min(x[1][0] for x in live)
        level = LEVELS[worst[1][0]][0]
        parts.append(f"Calidad del aire ahora: {level} en la estación de {worst[0]['name']}." if len(live) == 1 or least == worst[1][0] and len(live) == 1 else
                     f"Calidad del aire ahora: {level} en las {len(live)} estaciones con datos." if least == worst[1][0] else
                     f"Calidad del aire ahora: entre {LEVELS[least][0]} y {level}, según la estación.")
    else:
        parts.append("Las estaciones no han comunicado un índice actual.")
    if pollen:
        s, d = pollen[0]
        top = sorted(((v, k) for k, v in s["days"][d].items() if v > 0), reverse=True)[:3]
        parts.append(f"Último recuento de polen ({long_date(d)}): " + (", ".join(f"{PLANTS[k].split(' (')[0].lower()} {number(v)}" for v, k in top) + " granos/m³." if top else "sin polen de las plantas mostradas."))
    lead = f"{name}, {now.day} de {MONTHS[now.month - 1]}. " + " ".join(parts)
    if pollen:
        title, h1 = f"Polen en {name}: último recuento y calidad del aire" + (" hoy" if live else ""), f"Polen y calidad del aire en {E(name)}"
    else:
        title, h1 = f"Calidad del aire en {name}" + (" hoy" if live else ": últimos datos medidos"), f"Calidad del aire en {E(name)}"
    body = [f'<nav><a href="{base}/es/">Todas las localidades</a></nav><h1>{h1}</h1><p class="sub">Datos de las redes oficiales, actualizados automáticamente. Página del {now:%d/%m/%Y, %H:%M} (hora peninsular).</p><p>{E(lead)}</p>']
    if live:
        rows = "".join(f'<tr><th scope="row">{E(s["name"])}<br><small>{KIND.get(s["type"], "")}</small></th><td>{level_span(v[0], "" if v[1] else " *")}</td><td>{E(DUE.get(v[2], "–"))}</td></tr>' for s, v in live)
        note = " * No todos los contaminantes tienen datos en esta hora." if any(not v[1] for _, v in live) else ""
        body.append(f'<section><h2>Calidad del aire ahora</h2><table><thead><tr><th>Estación</th><th>Índice</th><th>Debido a</th></tr></thead><tbody>{rows}</tbody></table>'
                    f'<p class="meta">Índice Nacional de Calidad del Aire (ICA), según el MITECO, última hora publicada. Tiene seis niveles, de «buena» a «extremadamente desfavorable»; lo determina el contaminante más desfavorable.{note}</p></section>')
    if days:
        latest = {}
        for s, d in days:
            latest.setdefault(d, []).append(s)
        for d in sorted(latest, reverse=True)[:1]:
            rows = "".join(f'<tr><th scope="row">{E(s["name"])}</th>' + "".join(f'<td>{number(s["days"][d][k]) if k in s["days"][d] else "–"}</td>' for k, _, _ in VALUES) + "</tr>" for s in latest[d])
            body.append(f'<section><h2>Valores medidos el {long_date(d)}</h2><div style="overflow-x:auto"><table><thead><tr><th>Estación</th>' + "".join(f"<th>{n}</th>" for _, n, _ in VALUES) + f'</tr></thead><tbody>{rows}'
                        f'<tr><th scope="row"><small>Valor guía de la OMS</small></th>' + "".join(f"<td><small>{w}</small></td>" for _, _, w in VALUES) + '</tr></tbody></table></div>'
                        '<p class="meta">Media diaria en µg/m³; ozono: media máxima de ocho horas. Solo se incluyen días con al menos 18 horas de mediciones. Es el último día completo del que alguna estación de la localidad ha comunicado datos.</p></section>')
    for s, d in pollen:
        found = sorted(((v, k) for k, v in s["days"][d].items() if v > 0), key=lambda x: -x[0])
        rows = "".join(f'<tr><th scope="row">{E(PLANTS[k])}</th><td>{number(v)} granos/m³</td></tr>' for v, k in found) or '<tr><td>Sin polen de las plantas mostradas.</td></tr>'
        body.append(f'<section><h2>Polen: recuento del {long_date(d)}</h2><table><tbody>{rows}</tbody></table><p class="meta">Captador {E(s["name"])}, {E(s["source"])}. Granos contados al microscopio; media diaria. '
                    'Los recuentos se publican con uno o varios días de retraso; no son una previsión. La cantidad de polen no dice cuánto reaccionará cada persona.</p></section>')
    return page(title, lead if len(lead) <= 300 else lead[:297].rsplit(" ", 1)[0] + " …", f"/es/{t['slug']}/", "".join(body), "es", FOOTER.replace("{base}", base))


def build(root, out, now, base, page, ua):
    """Writes out/es/... and returns the paths for the sitemap."""
    data = json.loads((root / "archive" / "es" / "latest.json").read_text(encoding="utf-8"))
    names = json.loads((root / "data" / "es_towns.json").read_text(encoding="utf-8"))
    try:
        index = load_index(now, ua)
    except Exception as e:   # the hourly index is an extra
        print(f"warning: no Spanish air index ({type(e).__name__})")
        index = {}
    today, towns = now.date(), {}
    stations = {s["id"]: {**s, "name": nice(s["name"])} for s in data["air"]}
    age = lambda d: (today - date.fromisoformat(d)).days
    for sid, s in sorted(stations.items(), key=lambda x: x[1]["name"]):
        code = sid[:5]
        if code not in names:
            continue
        t = towns.setdefault(code, {"name": names[code], "code": code, "live": [], "days": [], "pollen": []})
        if sid in index:
            t["live"].append((s, index[sid]))
        for d in s["days"]:
            if age(d) <= AIR_DAYS:
                t["days"].append((s, d))
    for s in data["pollen"]:
        d = max(s["days"])
        for t in towns.values():
            if age(d) <= POLLEN_DAYS and (s["name"] == t["name"] or s["name"].startswith(t["name"] + "-")):
                t["pollen"].append((s, d))
    towns = sorted((t for t in towns.values() if t["live"] or t["days"]), key=lambda t: slug(t["name"]))
    used = set()
    for t in towns:
        t["slug"] = slug(t["name"]) if slug(t["name"]) not in used else f'{slug(t["name"])}-{t["code"]}'
        used.add(t["slug"])
        (out / "es" / t["slug"]).mkdir(parents=True)
        (out / "es" / t["slug"] / "index.html").write_text(town_page(t, now, base, page), encoding="utf-8")
    link = lambda t: f'<li><a href="{base}/es/{t["slug"]}/">{E(t["name"])}</a></li>'
    groups = {}
    for t in towns:
        groups.setdefault(PROVINCES[t["code"][:2]], []).append(t)
    count = {}
    for t in towns:
        for _, v in t["live"]:
            count[v[0]] = count.get(v[0], 0) + 1
    with_pollen = [t for t in towns if t["pollen"]]
    now_box = (f'<section><h2>Calidad del aire ahora</h2><p>{sum(count.values())} estaciones con índice actual:</p><ul class="parts">' + "".join(f'<li>{level_span(k)}<span></span><span>{count[k]}</span></li>' for k in sorted(count))
               + '</ul><p class="meta">Índice Nacional de Calidad del Aire (ICA), según el MITECO, última hora publicada.</p></section>') if count else ""
    pollen_box = (f'<section><h2>Polen</h2><p>Recuento reciente en: ' + ", ".join(f'<a href="{base}/es/{t["slug"]}/">{E(t["name"])}</a>' for t in with_pollen) + '.</p>'
                  '<p class="meta">Solo conocemos recuentos diarios abiertos de la Comunidad de Madrid y, con retraso, de Euskadi. Para otras zonas no mostramos polen en lugar de estimarlo.</p></section>') if with_pollen else ""
    body = (f'<h1>Calidad del aire y polen en España</h1><p class="sub">Datos medidos en {len(towns)} localidades. Página del {now:%d/%m/%Y, %H:%M} (hora peninsular).</p>{now_box}{pollen_box}<h2 style="margin-top:24px">Localidades por provincia</h2>'
            + "".join(f'<section><h2>{E(p)}</h2><ul class="cities">{"".join(link(t) for t in ts)}</ul></section>' for p, ts in sorted(groups.items(), key=lambda x: slug(x[0]))))
    (out / "es" / "index.html").write_text(page("Calidad del aire y polen en España: datos por localidad", f"Calidad del aire medida en {len(towns)} localidades de España y recuentos de polen de la Comunidad de Madrid. Datos oficiales, actualizados automáticamente.",
                                                "/es/", body, "es", FOOTER.replace("{base}", base)), encoding="utf-8")
    print(f"ok: Spain {len(towns)} pages, {sum(bool(t['live']) for t in towns)} with current index, {len(with_pollen)} with pollen")
    return ["/es/"] + [f"/es/{t['slug']}/" for t in towns]
