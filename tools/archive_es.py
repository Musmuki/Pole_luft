"""Daily copy of MEASURED air quality and pollen for Spain (public open data, whole country, no location is sent).

archive/es/<year>/<date>_air.csv    station, pm25, pm10, no2 (daily means, µg/m³), o3_max8h (highest 8-hour mean)
archive/es/<year>/<date>_pollen.csv station, type, grains per m³ (daily mean; written when the count is published, can lag days)
archive/es/latest.json              the newest finished days of every station with its position, for the EARTH phone app

Sources: European Environment Agency (EEA), up-to-date measurements reported by Spain (CC BY 4.0); station list MITECO
(ica.miteco.es); pollen Comunidad de Madrid, Red Palinocam (CC BY) and Open Data Euskadi. All values are preliminary.
A day needs MIN_HOURS valid hours, else the value is left out. Needs pyarrow (EEA delivers Parquet).

    python tools/archive_es.py [days back, default 4]
"""
import csv
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq

OUT = Path(__file__).resolve().parent.parent / "archive" / "es"
UA = {"User-Agent": "Mozilla/5.0 (pollen-luft-archive/1.0; daily copy of public open data)"}
EEA = "https://eeadmz1-downloads-api-appservice.azurewebsites.net/ParquetFile"
STATIONS = "https://ica.miteco.es/datos/ica-ultima-hora.csv"
MADRID = "https://datos.comunidad.madrid/dataset/"
MADRID_COUNTS = MADRID + "e608aace-3593-43a3-8c91-02332137fa83/resource/1f2c4851-b69b-4daa-85ae-89f56cabc67d/download/mediciones_polen.csv"
MADRID_SITES = MADRID + "32eadfbb-6954-413d-83ed-7ceb77de72a9/resource/763f86ed-1f4d-4890-8ff8-a86910a2fe73/download/captadores_polen.csv"
EUSKADI = "https://opendata.euskadi.eus/contenidos/ds_informes_estudios/mediciones_polen_{y}/es_def/adjuntos/{c}.csv"
EUSKADI_SITES = {"Bilbao": (43.263, -2.935), "Vitoria": (42.847, -2.673), "Donostia": (43.318, -1.981)}  # city centres, the file has no position
POLLUTANTS = [("pm25", "PM2.5"), ("pm10", "PM10"), ("no2", "NO2"), ("o3_max8h", "O3")]
MIN_HOURS = 18
POLLEN_DAYS = 14   # an older count says nothing about today
# one name per plant, so that Madrid (Spanish) and the Basque Country (Latin) read the same
TYPES = {"cypress": ("cupres", "cupress"), "plane tree": ("platanus", "plátano", "platano"), "nettle and pellitory": ("urtic", "ortiga"), "grass": ("poaceae", "gram"),
         "olive": ("olea", "olivo"), "birch": ("betula", "abedul"), "alder": ("alnus", "aliso"), "hazel": ("corylus", "avellano"), "ash": ("fraxinus", "fresno"),
         "oak": ("quercus",), "pine": ("pinus", "pino", "pináceas"), "poplar": ("populus", "chopo"), "elm": ("ulmus", "olmo"), "plantain": ("plantago", "llant"),
         "goosefoot": ("chenopo", "quenopo", "amarant"), "mugwort": ("artemisia", "artemisa")}


def get(url, body=None, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body and json.dumps(body).encode(), headers={**UA, **({"Content-Type": "application/json"} if body else {})})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(8 * (i + 1))


def text(raw):
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def number(v):
    try:
        return float(str(v).strip().replace(",", "."))
    except ValueError:
        return None


def plant(name):
    n = name.lower()
    return next((k for k, words in TYPES.items() if any(n.startswith(w) or f" {w}" in n or f"/{w}" in n or f"({w}" in n for w in words)), None)


def day_values(hours, column):
    """{hour 0..23: value} of one day -> the day's value, or None if too few hours were measured."""
    if len(hours) < MIN_HOURS:
        return None
    if column != "o3_max8h":
        return round(sum(hours.values()) / len(hours), 1)
    means = [sum(w) / len(w) for h in range(17) if len(w := [hours[x] for x in range(h, h + 8) if x in hours]) >= 6]
    return round(max(means), 1) if means else None


def air(first, last):
    """{date: {station: {column: value}}}; times are used as the EEA delivers them."""
    days = defaultdict(lambda: defaultdict(dict))
    for column, name in POLLUTANTS:
        body = {"countries": ["ES"], "cities": [], "pollutants": [name], "dataset": 1, "source": "Api", "aggregationType": "hour",
                "dateTimeStart": f"{first}T00:00:00Z", "dateTimeEnd": f"{last + timedelta(days=1)}T00:00:00Z"}
        hours = defaultdict(dict)
        with zipfile.ZipFile(io.BytesIO(get(EEA, body))) as z:
            for f in z.namelist():
                for r in pq.read_table(io.BytesIO(z.read(f)), columns=["Samplingpoint", "Start", "Value", "Unit", "AggType", "Validity"]).to_pylist():
                    v = float(r["Value"]) if r["Value"] is not None else None
                    if r["Validity"] < 1 or v is None or v < 0 or v > 2000 or r["AggType"] != "hour" or r["Unit"] != "ug.m-3":
                        continue
                    point = r["Samplingpoint"].split("/")[-1]              # SP_<station>_<pollutant>_<method>
                    hours[point, r["Start"].date()][r["Start"].hour] = v
        best = {}
        for (point, day), h in hours.items():                              # two devices at one station: the fuller day wins
            key = (point.split("_")[1].zfill(8), day)
            if len(h) > len(best.get(key, {})):
                best[key] = h
        for (station, day), h in best.items():
            v = day_values(h, column)
            if v is not None and first <= day <= last:
                days[day.isoformat()][station][column] = v
        time.sleep(2)
    return days


def stations():
    out = {}
    for r in csv.DictReader(io.StringIO(text(get(STATIONS)))):
        lat, lon = number(r["latitud"]), number(r["longitud"])
        if lat and lon:
            out[r["cod_estacion"].zfill(8)] = {"name": r["nombre"].title(), "type": r["tipo"].lower(), "lat": lat, "lon": lon}
    return out


def pollen_madrid():
    sites = {r["codigo"]: r for r in csv.DictReader(io.StringIO(text(get(MADRID_SITES))), delimiter=";")}
    counts = defaultdict(lambda: defaultdict(dict))
    for r in csv.DictReader(io.StringIO(text(get(MADRID_COUNTS))), delimiter=";"):
        k, v = plant(r["tipo_polinico"]), number(r["granos_de_polen_x_metro_cubico"])
        if k and v is not None:
            counts[r["captador"]][r["fecha_lectura"][:10]][k] = v
    return [{"id": f"madrid-{c}", "name": sites[c]["nombre"], "lat": number(sites[c]["lat_epsg4258"]), "lon": number(sites[c]["long_epsg4258"]),
             "source": "Comunidad de Madrid, Red Palinocam", "days": d} for c, d in counts.items() if c in sites and number(sites[c]["lat_epsg4258"])]


def pollen_euskadi(today):
    months = {m: i + 1 for i, m in enumerate(["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"])}
    out = []
    for city, (lat, lon) in EUSKADI_SITES.items():
        days = {}
        for year in {today.year, (today - timedelta(days=POLLEN_DAYS)).year}:
            try:
                rows = list(csv.reader(io.StringIO(text(get(EUSKADI.format(y=year, c=city), tries=2))), delimiter=";"))
            except OSError:
                continue   # in the first days of January the new file is not there yet
            head = next((r for r in rows if r and r[0].strip() == str(year)), None)
            for r in rows if head else []:
                m = re.match(r"(\d{1,2})\s+([A-Za-z]{3})", r[0]) if r else None
                if not m or m[2].lower() not in months:
                    continue
                v = {plant(h): number(x) for h, x in zip(head[2:], r[2:]) if plant(h) and number(x) is not None}
                if v:
                    days[date(year, months[m[2].lower()], int(m[1])).isoformat()] = v
        out.append({"id": f"euskadi-{city}", "name": city, "lat": lat, "lon": lon, "source": "Open Data Euskadi", "days": days})
    return out


def write_csv(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)


def main(argv):
    today = (datetime.now(timezone.utc) + timedelta(hours=1)).date()
    first, last = today - timedelta(days=int(argv[0]) if argv else 4), today - timedelta(days=1)
    problems, latest = [], OUT / "latest.json"
    old = json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else {"air": [], "pollen": []}
    result = {"made": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": "EEA / MITECO, Comunidad de Madrid (Red Palinocam), Open Data Euskadi", **old}
    result["made"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        days, where = air(first, last), stations()
        for d, st in days.items():
            write_csv(OUT / d[:4] / f"{d}_air.csv", ["station"] + [c for c, _ in POLLUTANTS], [[s] + [st[s].get(c, "") for c, _ in POLLUTANTS] for s in sorted(st)])
        if max((len(s) for s in days.values()), default=0) < 100:
            raise ValueError(f"only {[(d, len(s)) for d, s in days.items()]} stations")
        result["air"] = [{"id": s, **where[s], "days": {d: st[s] for d, st in sorted(days.items()) if s in st}} for s in sorted(where) if any(s in st for st in days.values())]
        write_csv(OUT / "stations.csv", ["station", "name", "type", "latitude", "longitude"], [[s, w["name"], w["type"], w["lat"], w["lon"]] for s, w in sorted(where.items())])
    except Exception as e:   # one source down must not cost the others; the old values keep their dates
        problems.append(f"air: {e!r}")
    sites = []
    for name, work in (("madrid", pollen_madrid), ("euskadi", lambda: pollen_euskadi(today))):
        try:
            sites += work()
        except Exception as e:
            problems.append(f"{name}: {e!r}")
            sites += [s for s in old["pollen"] if s["id"].startswith(name)]
    since = (today - timedelta(days=POLLEN_DAYS)).isoformat()
    by_day = defaultdict(list)
    for s in sites:
        s["days"] = {d: v for d, v in sorted(s["days"].items()) if d >= since}
        for d, v in s["days"].items():
            by_day[d] += [[s["id"], k, x] for k, x in sorted(v.items())]
    for d, rows in by_day.items():
        write_csv(OUT / d[:4] / f"{d}_pollen.csv", ["station", "type", "grains_per_m3"], sorted(rows))
    result["pollen"] = [s for s in sites if s["days"]]
    OUT.mkdir(parents=True, exist_ok=True)
    latest.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    print(f"air: {len(result['air'])} stations, newest {max((d for s in result['air'] for d in s['days']), default='-')}; "
          f"pollen: {[(s['name'], max(s['days'])) for s in result['pollen']]}; {latest.stat().st_size // 1024} KB")
    for p in problems:
        print("PROBLEM", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
