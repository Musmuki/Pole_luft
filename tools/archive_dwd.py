"""Save today's DWD health forecast files into archive/dwd/<year>/<date>_<name>.json (stdlib only).

DWD publishes only today + 2 days and keeps no public history, so a day not saved is lost.
Files: pollen (s31fg), Biowetter, thermal index (gt), UV index (uvi). Whole national files, no location involved.
Source: Deutscher Wetterdienst, https://opendata.dwd.de/climate_environment/health/alerts/ (CC BY 4.0).
Exit code 1 if any file failed (the others are still saved). Run daily by .github/workflows/archive-dwd.yml.
"""
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://opendata.dwd.de/climate_environment/health/alerts/"
FILES = {"pollen": "s31fg.json", "biowetter": "biowetter.json", "gt": "gt.json", "uvi": "uvi.json"}
UA = {"User-Agent": "pollen-luft-archive/1.0 (daily copy of public DWD open data)"}
ROOT = Path(__file__).resolve().parent.parent / "archive" / "dwd"


def fetch(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                raw = r.read()
            json.loads(raw.decode("utf-8"))   # only keep valid JSON
            return raw
        except (OSError, ValueError):
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))


def main():
    day = datetime.now(ZoneInfo("Europe/Berlin")).date()
    out = ROOT / str(day.year)
    out.mkdir(parents=True, exist_ok=True)
    failed = []
    for name, fname in FILES.items():
        target = out / f"{day}_{name}.json"
        try:
            target.write_bytes(fetch(BASE + fname))
            print(f"saved {target.relative_to(ROOT.parent.parent)} ({target.stat().st_size} bytes)")
        except Exception as e:
            failed.append(name)
            print(f"FAILED {name}: {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
