#!/usr/bin/env python3
"""
Fetch historical occupancy data from countee.ch for Bäder Wädenswil wellness.

Usage:
    COUNTEE_PASSWORD=yourpassword python fetch_wellness.py [timeframe_seconds]
    COUNTEE_PASSWORD=yourpassword python fetch_wellness.py 604800 --csv > wellness.csv
    COUNTEE_PASSWORD=yourpassword python fetch_wellness.py 172800 --append wellness_history.csv

Timeframe:  43200=12h  86400=24h  172800=48h  604800=7d  2592000=30d
--append FILE  merge new rows into FILE, deduplicating by event id (for cron use)
"""
import os, sys, json, csv, io
from datetime import datetime, timezone
from pathlib import Path
import requests

TOKEN_URL = "https://www.startupuniverse.ch/api/1.1/oauth2/token"
DATA_URL  = "https://www.startupuniverse.ch/api/1.1/de/counters/417/items"
CLIENT_ID = "Ocnteeh22hsAP4n2drKsdfa01oLALlpwpanyo83lnfslkenfds"
BASE_HEADERS = {"Origin": "https://www.countee.ch", "Referer": "https://www.countee.ch/"}


def get_token(email, password):
    r = requests.post(TOKEN_URL, json={
        "grant_type": "password", "client_id": CLIENT_ID,
        "username": email, "password": password,
    }, headers=BASE_HEADERS)
    r.raise_for_status()
    return r.json()["access_token"]


def fetch_items(token, timeframe):
    r = requests.get(DATA_URL, params={"timeframe": timeframe},
        headers={**BASE_HEADERS, "Authorization": f"Bearer {token}"})
    r.raise_for_status()
    return r.json()


def to_csv(data):
    # Response shape: {"response": {"data": [...]}}
    items = data.get("response", {}).get("data", [])
    if not items:
        sys.exit(f"No items found. Raw:\n{json.dumps(data, indent=2)}")
    # Add human-readable timestamp
    for row in items:
        ts = row.get("ts_created")
        if ts:
            row["datetime"] = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    fields = ["datetime", "ts_created", "id", "counter_id", "val", "val_count", "type"]
    fields += [k for k in items[0].keys() if k not in fields]
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=fields)
    w.writeheader(); w.writerows(items)
    return out.getvalue()


def parse_flags(argv):
    args, flags, options = [], set(), {}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a == "--append" and i + 1 < len(argv):
            options["append"] = argv[i + 1]; i += 2
        elif a.startswith("--"):
            flags.add(a); i += 1
        else:
            args.append(a); i += 1
    return args, flags, options


def append_to_history(history_file: str, new_items: list[dict]):
    path = Path(history_file)
    existing: dict[int, dict] = {}

    if path.exists():
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                existing[int(row["id"])] = row

    before = len(existing)
    for row in new_items:
        existing[int(row["id"])] = row

    rows = sorted(existing.values(), key=lambda r: int(r["ts_created"]))
    fields = ["datetime", "ts_created", "id", "counter_id", "val", "val_count", "type"]
    fields += [k for k in rows[0].keys() if k not in fields]

    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)

    added = len(existing) - before
    print(f"History: {before} existing + {added} new = {len(existing)} total rows → {history_file}", file=sys.stderr)


def main():
    email    = os.environ.get("COUNTEE_EMAIL", "nilsratnaweera@hotmail.com")
    password = os.environ.get("COUNTEE_PASSWORD")
    if not password:
        sys.exit("Set COUNTEE_PASSWORD environment variable")

    args, flags, options = parse_flags(sys.argv)
    timeframe = int(args[0]) if args else 43200

    print(f"Authenticating as {email}...", file=sys.stderr)
    token = get_token(email, password)
    print(f"Fetching {timeframe}s = {timeframe/3600:.1f}h of data...", file=sys.stderr)
    data = fetch_items(token, timeframe)

    items = data.get("response", {}).get("data", [])
    print(f"Got {len(items)} events.", file=sys.stderr)

    if "append" in options:
        # Add datetime field before merging
        for row in items:
            ts = row.get("ts_created")
            if ts:
                row["datetime"] = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        append_to_history(options["append"], items)
    elif "--csv" in flags:
        print(to_csv(data))
    else:
        print(json.dumps(data, indent=2))

if __name__ == "__main__":
    main()
