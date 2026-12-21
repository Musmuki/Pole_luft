"""Assign every city to its DWD pollen part region and Biowetter zone by coordinates (stdlib only).

Inputs: data/cities.json, data/dwd_Pollenfluggebiete.geojson, data/dwd_Biowettergebiete.geojson
  (DWD GeoServer WFS layers dwd:Pollenfluggebiete / dwd:Biowettergebiete, EPSG:4326, fetched 2026-12-21).
Output: data/regions.json (pollen, same format as before) and data/bio_zones.json.
A city counts as "sure" only if its point lies inside a region AND at least MARGIN_KM from every border,
so a city near a border gets no pollen / Biowetter rather than a guess.
  python tools/assign_regions.py [--check]   (--check: report only, write nothing)
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARGIN_KM = 5.0
# map layer names (abbreviated) -> zone names used in biowetter.json
BIO_NAME = {
    "Schles.-Holst., Hamburg, Bremen, nörd. Niedersach.": "Schleswig-Holstein, Hamburg, nördl. Niedersachsen, Bremen",
    "Mecklenburg-Vorpommern": "Mecklenburg-Vorpommern",
    "Südwestliches Niedersachsen, Nordrhein-Westfalen": "Südwestliches Niedersachsen, Nordrhein-Westfalen",
    "Östliches und südliches Niedersachsen": "Östliches und südliches Niedersachsen",
    "Berlin, Brandenburg, nördliches Sachsen-Anhalt": "Berlin, Brandenburg und im nördlichen Sachsen-Anhalt",
    "Südliches Sachsen-Anhalt, Thüringen, Sachsen": "südl. Sachsen-Anhalt, Thüringen, Sachsen",
    "Hessen, Rheinland-Pfalz, Saarland": "Hessen, Rheinland-Pfalz, Saarland",
    "Baden": "Baden",
    "Württemberg, Franken ohne östliches Oberfranken": "Württemberg, Franken ohne östl. Oberfranken",
    "Niederbayern, Oberpfalz, östliches Oberfranken": "Niederbayern, Oberpfalz, östl. Oberfranken",
    "Schwaben, Oberbayern": "Schwaben, Oberbayern",
}


def rings(geom):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [ring for poly in polys for ring in poly]   # outer + holes; even-odd rule handles holes


def inside(lon, lat, rs):
    hit = False
    for ring in rs:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                hit = not hit
    return hit


def border_km(lon, lat, rs):
    kx, ky = 111.32 * math.cos(math.radians(lat)), 110.57   # local km per degree
    best = float("inf")
    for ring in rs:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            ax, ay, bx, by = (x1 - lon) * kx, (y1 - lat) * ky, (x2 - lon) * kx, (y2 - lat) * ky
            dx, dy = bx - ax, by - ay
            t = max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy))) if dx or dy else 0.0
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def load(name):
    feats = json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))["features"]
    return [(f["properties"], rings(f["geometry"])) for f in feats]


def locate(lon, lat, areas):
    """(properties of the area containing the point, km to the nearest OTHER area).
    Distance to other areas only: a national border or the coast is no ambiguity."""
    home = next((p for p, rs in areas if inside(lon, lat, rs)), None)
    if home is None:
        return None, 0.0
    key = home["GF"]
    return home, min((border_km(lon, lat, rs) for p, rs in areas if p["GF"] != key), default=float("inf"))


def city_point(c):
    pts = [(s["lon"], s["lat"]) for s in c["stations"]]
    return sorted(x for x, _ in pts)[len(pts) // 2], sorted(y for _, y in pts)[len(pts) // 2]   # median


def main(check=False):
    cities = json.loads((ROOT / "data" / "cities.json").read_text(encoding="utf-8"))
    pollen, bio = load("dwd_Pollenfluggebiete.geojson"), load("dwd_Biowettergebiete.geojson")
    regions, zones, stats = {}, {}, {"pollen_sure": 0, "pollen_border": 0, "pollen_outside": 0, "bio_sure": 0, "bio_border": 0}
    for c in cities:
        key = f'{c["state"]}|{c["name"]}'
        lon, lat = city_point(c)
        p, d = locate(lon, lat, pollen)
        if p is None:
            regions[key] = {"region_id": None, "partregion_id": None, "sure": False,
                            "source": "outside all DWD pollen areas (DWD Pollenfluggebiete)"}
            stats["pollen_outside"] += 1
        else:
            gf = int(p["GF"])
            sure = d >= MARGIN_KM
            regions[key] = {"region_id": gf // 10 * 10, "partregion_id": gf if gf % 10 else -1, "sure": sure,
                            "source": f"DWD Pollenfluggebiete (WFS, 2026-12-21): {p['GEN']}, {d:.1f} km to nearest border"
                                      + ("" if sure else f" (< {MARGIN_KM:g} km: not used)")}
            stats["pollen_sure" if sure else "pollen_border"] += 1
        b, db = locate(lon, lat, bio)
        if b is not None:
            zones[key] = {"zone": BIO_NAME[b["GEN"]], "sure": db >= MARGIN_KM, "border_km": round(db, 1)}
            stats["bio_sure" if db >= MARGIN_KM else "bio_border"] += 1
    print(stats)
    if not check:
        (ROOT / "data" / "regions.json").write_text(json.dumps(regions, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "data" / "bio_zones.json").write_text(json.dumps(zones, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return regions, zones


if __name__ == "__main__":
    main(check="--check" in sys.argv)
