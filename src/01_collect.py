"""Step 1 - download raw data from the original public sources.

Raw files are saved unchanged into data/raw/<source>/ and every download is
recorded in data/raw/manifest.csv (url, file, bytes, sha256, timestamp), so
the exact input of the analysis can be traced and re-checked.

Run:  python src/01_collect.py            (skips files that already exist)
      python src/01_collect.py --force    (downloads everything again)
"""
import csv
import hashlib
import json
import sys
import time
from datetime import datetime, timezone

import requests

from config import (NSC_GRP_SECTORS_ID, NSC_OPENDATA, NSC_REGIONAL, RAW, SOURCES,
                    USER_AGENT, WORLDBANK)

FORCE = "--force" in sys.argv
session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
manifest_rows = []


def get(url, tries=4):
    """GET with retries: the World Bank API sometimes returns an empty body."""
    last = None
    for attempt in range(tries):
        try:
            r = session.get(url, timeout=60)
            if r.status_code == 200 and r.content:
                return r
            last = f"HTTP {r.status_code}, {len(r.content)} bytes"
        except requests.RequestException as e:
            last = str(e)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"download failed: {url} ({last})")


def save(source, url, path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    manifest_rows.append({
        "source": source, "url": url, "file": str(path.relative_to(RAW)).replace("\\", "/"),
        "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(),
        "downloaded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    print(f"  saved {path.relative_to(RAW)} ({len(content):,} bytes)")


def fetch(source, url, path, validate=None):
    if path.exists() and not FORCE:
        content = path.read_bytes()
        manifest_rows.append({
            "source": source, "url": url, "file": str(path.relative_to(RAW)).replace("\\", "/"),
            "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest(),
            "downloaded_utc": "cached",
        })
        print(f"  cached {path.relative_to(RAW)}")
        return
    r = get(url)
    if validate:
        validate(r.content)
    save(source, url, path, r.content)
    time.sleep(0.5)  # be polite to the servers


def is_excel(content):
    # xlsx = zip ("PK"), old xls = OLE2 compound file
    if not (content[:2] == b"PK" or content[:4] == b"\xd0\xcf\x11\xe0"):
        raise ValueError("response is not an Excel file")


def is_wb_json(content):
    d = json.loads(content)
    if not (isinstance(d, list) and len(d) == 2 and d[1]):
        raise ValueError(f"unexpected World Bank payload: {content[:200]!r}")


def main():
    print("NSC dynamic series (Excel)")
    ids = sorted({v[0] for v in NSC_REGIONAL.values()} | {NSC_GRP_SECTORS_ID})
    for i in ids:
        url = SOURCES["NSC_XLSX"]["url"].format(id=i)
        cached = sorted((RAW / "nsc_xlsx").glob(f"{i}.xls*"))
        if cached and not FORCE:
            fetch("NSC_XLSX", url, cached[0])
            continue
        r = get(url)
        is_excel(r.content)
        ext = "xlsx" if r.content[:2] == b"PK" else "xls"  # NSC mixes both formats
        save("NSC_XLSX", url, RAW / "nsc_xlsx" / f"{i}.{ext}", r.content)
        time.sleep(0.5)

    print("NSC Open Data API (JSON)")
    for key, (cat, *_rest) in NSC_OPENDATA.items():
        url = SOURCES["NSC_OPENDATA"]["url"].format(id=cat)
        fetch("NSC_OPENDATA", url, RAW / "nsc_opendata" / f"{cat}.json",
              validate=lambda c: json.loads(c)["data"])

    print("World Bank API (JSON)")
    for key, (code, *_rest) in WORLDBANK.items():
        url = SOURCES["WORLDBANK"]["url"].format(id=code)
        fetch("WORLDBANK", url, RAW / "worldbank" / f"{code}.json", validate=is_wb_json)

    print("geoBoundaries (GeoJSON)")
    geo_path = RAW / "geo" / "kgz_adm1.geojson"
    if geo_path.exists() and not FORCE:
        fetch("GEOBOUNDARIES", "cached", geo_path)
    else:
        meta = get(SOURCES["GEOBOUNDARIES"]["url"]).json()
        fetch("GEOBOUNDARIES", meta["simplifiedGeometryGeoJSON"], geo_path,
              validate=lambda c: json.loads(c)["features"])

    with open(RAW / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest_rows[0]))
        w.writeheader()
        w.writerows(manifest_rows)
    print(f"manifest: {len(manifest_rows)} files -> {RAW / 'manifest.csv'}")


if __name__ == "__main__":
    main()
