"""Daily archive of MEASURED air quality for all of Germany (Umweltbundesamt), one small CSV per day.

archive/uba/<year>/<date>.csv, one row per station:
  station_id, pm10, pm25 (official daily means), no2_mean, no2_hours (mean of hourly values),
  o3_max8h, o3_hours (highest 8-hour running mean of the day), all in µg/m³.
A daily NO2/O3 value is written only if at least MIN_HOURS hours were measured (else empty).
archive/uba/stations.csv: all stations with position, setting and type (Verkehr / Hintergrund / Industrie).

Whole national data only, no location is sent. Source: Umweltbundesamt, Luftdaten API v3
(https://luftdaten.umweltbundesamt.de), data "Datenlizenz Deutschland – Namensnennung – Version 2.0".
UBA data are preliminary for the current year and may be corrected later; re-running a day overwrites it.

  python tools/archive_uba.py                       # yesterday, and every gap of the last RETRY_DAYS days
  python tools/archive_uba.py 2025-08-07 2026-12-20 # backfill a range (fetched in month chunks)
"""
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

API = "https://luftdaten.umweltbundesamt.de/api/air-data/v3/"
UA = {"User-Agent": "pollen-luft-archive/1.0 (daily copy of public UBA open data)"}
OUT = Path(__file__).resolve().parent.parent / "archive" / "uba"
MIN_HOURS = 18
RETRY_DAYS = 14      # the service is sometimes down for a day or answers with nothing; the daily run asks again this long
DAILY_SECONDS = 240  # the daily run starts no new request after this time (the whole GitHub job has 10 minutes)
MIN_STATION_LIST = 1000  # the full list has far more; a shorter answer never replaces the saved one
# (column, component id, scope id): scope 1 = official daily mean, 2 = hourly mean, 4 = 8-hour running mean (hourly)
SERIES = [("pm10", 1, 1), ("pm25", 9, 1), ("no2", 5, 2), ("o3", 3, 4)]


def get(path, tries=4, timeout=180):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + path, headers=UA), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 410:   # UBA answers 410 when there is no data for the request
                return {"data": {}}
            if i == tries - 1:
                raise
        except (OSError, ValueError):
            if i == tries - 1:
                raise
        time.sleep(10 * (i + 1))


def fetch_series(col, comp, scope, start, end, tries=4, timeout=180):
    """{date: {station: [values]}} for one pollutant. An empty answer for a range is not trusted: the service
    sometimes answers large requests with no data (seen 2026-12-21: whole months missing at random), so the
    range is split and asked again, down to single days. A single empty day is asked three times (seen 2026-12-31:
    PM2.5 of a complete day came back empty); after that it counts as empty."""
    for _ in range(3 if start == end else 1):
        d = get(f"measures/json?date_from={start}&date_to={end}&time_from=1&time_to=24"
                f"&component={comp}&scope={scope}&lang=de", tries, timeout)
        time.sleep(2)
        data = d.get("data") or {}
        if data:
            break
    if not data and start < end:
        mid = start + (end - start) / 2
        a = fetch_series(col, comp, scope, start, mid, tries, timeout)
        b = fetch_series(col, comp, scope, mid + timedelta(days=1), end, tries, timeout)
        return {**a, **b}
    out = defaultdict(lambda: defaultdict(list))
    for sid, vals in data.items():
        for ts, rec in vals.items():
            if rec[2] is not None:
                out[ts[:10]][sid].append(float(rec[2]))
    return out


def fetch_range(start, end, series=SERIES, tries=4, timeout=180):
    """{date: {station: {column: value}}} for start..end inclusive."""
    days = defaultdict(lambda: defaultdict(dict))
    for col, comp, scope in series:
        for day, stations in fetch_series(col, comp, scope, start, end, tries, timeout).items():
            for sid, vals in stations.items():
                if scope == 1:
                    days[day][sid][col] = vals[0]
                    continue
                n = len(vals)
                days[day][sid][f"{col}_hours"] = n
                if n >= MIN_HOURS:
                    key = "no2_mean" if col == "no2" else "o3_max8h"
                    days[day][sid][key] = round(sum(vals) / n, 1) if col == "no2" else max(vals)
    return days


def write_day(day, stations):
    """Merge into an existing day file: a new non-empty value wins, an old value is kept if the new answer lacks it."""
    out = OUT / day[:4]
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{day}.csv"
    cols = ["station_id", "pm10", "pm25", "no2_mean", "no2_hours", "o3_max8h", "o3_hours"]
    merged = defaultdict(dict)
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                merged[r["station_id"]].update({c: r[c] for c in cols[1:] if r.get(c) not in (None, "")})
    for sid, vals in stations.items():
        merged[sid].update({c: v for c, v in vals.items() if v not in (None, "")})
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for sid in sorted(merged, key=int):
            w.writerow([sid] + [merged[sid].get(c, "") for c in cols[1:]])


def completeness(start, end, min_stations=50):
    """Days in start..end where a pollutant has fewer than min_stations values in the archive."""
    gaps = defaultdict(list)
    for i in range((end - start).days + 1):
        day = (start + timedelta(days=i)).isoformat()
        path = OUT / day[:4] / f"{day}.csv"
        rows = list(csv.DictReader(open(path, encoding="utf-8"))) if path.exists() else []
        for c in ("pm10", "pm25", "no2_mean", "o3_max8h"):
            if sum(1 for r in rows if r[c]) < min_stations:
                gaps[c].append(day)
    return gaps


def write_stations():
    """Refresh the station list. A broken or short answer (seen 2026-12-24 and 12-31) leaves the saved list as it is."""
    try:
        s = get("stations/json?lang=de", tries=2, timeout=60)
    except (OSError, ValueError) as e:
        print(f"station list not refreshed: {e!r}")
        return
    idx = s.get("indices")
    if not idx or len(s.get("data") or {}) < MIN_STATION_LIST:
        print("station list not refreshed: incomplete answer, saved list kept")
        return
    keep = ["station id", "station code", "station name", "station city", "station latitude", "station longitude",
            "station active from", "station active to", "station setting short name", "station type name"]
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "stations.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([k.replace("station ", "").replace(" ", "_") for k in keep])
        for row in sorted(s["data"].values(), key=lambda r: int(r[0])):
            w.writerow([row[idx.index(k)] for k in keep])


def daily(today):
    """Yesterday plus what is still missing from the days before, each pollutant on its own: one failure loses nothing else."""
    stop, yesterday = time.monotonic() + DAILY_SECONDS, (today - timedelta(days=1)).isoformat()
    column = {"pm10": "pm10", "pm25": "pm25", "no2": "no2_mean", "o3": "o3_max8h"}
    gaps = completeness(today - timedelta(days=RETRY_DAYS), today - timedelta(days=1))
    todo = sorted(((day, s) for s in SERIES for day in gaps.get(column[s[0]], [])), key=lambda t: t[0], reverse=True)
    for day, (col, comp, scope) in todo:
        if time.monotonic() > stop:
            print("time is up, the rest is tried tomorrow")
            break
        d = date.fromisoformat(day)
        try:
            days = fetch_range(d, d, [(col, comp, scope)], tries=2, timeout=60)
        except (OSError, ValueError) as e:
            print(f"{day} {col}: no answer ({e!r})")
            continue
        if days.get(day):
            write_day(day, days[day])
        print(f"{day} {col}: {len(days.get(day, {}))} stations")
    left = completeness(today - timedelta(days=RETRY_DAYS), today - timedelta(days=1))
    for c, missing in left.items():
        print(f"STILL MISSING {c}: {', '.join(missing)}")
    return 1 if all(yesterday in left.get(c, []) for c in column.values()) else 0


def main(argv):
    today = datetime.now(ZoneInfo("Europe/Berlin")).date()
    if not argv:
        code = daily(today)
        write_stations()
        return code
    start = date.fromisoformat(argv[0])
    end = date.fromisoformat(argv[1]) if len(argv) > 1 else start
    write_stations()
    n = 0
    cur = start
    while cur <= end:   # month-sized chunks keep each answer below ~20 MB
        chunk_end = min(end, cur + timedelta(days=30))
        days = fetch_range(cur, chunk_end)
        for i in range((chunk_end - cur).days + 1):
            day = (cur + timedelta(days=i)).isoformat()
            if days.get(day):
                write_day(day, days[day])
                n += 1
        print(f"{cur}..{chunk_end}: {sum(1 for d in days if days[d])} days with data")
        cur = chunk_end + timedelta(days=1)
    gaps = completeness(start, end)
    for c, days_missing in gaps.items():
        print(f"STILL MISSING {c}: {len(days_missing)} days, e.g. {days_missing[:5]}")
    print(f"done: {n} day files in {OUT}")
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
