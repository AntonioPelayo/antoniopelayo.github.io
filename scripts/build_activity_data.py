#!/usr/bin/env python3
"""
Build the public homepage grid from a Garmin FIT archive and a manual trip log.
"""
import argparse
import csv
import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

DEV = Path(__file__).resolve().parent.parent
REPO = DEV.parent
# GARMIN_FIT_DIR = REPO.parent.parent / "data" / "GARMIN" / "Activity"
GARMIN_FIT_DIR = REPO.parent.parent / "data" / "GARMIN" / "Activity"
MANUAL_CSV = DEV / "data" / "activities.csv"
OUTPUT_JSON = REPO / "data" / "activity-data.json"

# Garmin stores UTC; an evening run in California is "tomorrow" in UTC.
LOCAL_TZ = ZoneInfo("America/Los_Angeles")

# Days before this are left out of the published grid.
START_DATE = date(2025, 1, 1)

# Logged in activities.csv but kept off the site, which focuses on
# fitness and outdoors. Remove one from this set to publish it again.
HIDDEN_CATEGORIES = {"roadtrip", "vacation"}

# (Garmin sport, sub_sport) -> category. Garmin's "generic" running is
# a road run; treadmill counts as road too.
GARMIN_MAP = {
    ("running", "trail"): "trail_run",
    ("running", "generic"): "road_run",
    ("running", "street"): "road_run",
    ("running", "track"): "road_run",
    ("running", "treadmill"): "road_run",
    ("hiking", "generic"): "hiking",
    ("hiking", "rucking"): "hiking",
}

MANUAL_ALIASES = {
    "hike": "hiking",
    "hiking": "hiking",
    "run": "road_run",
    "road run": "road_run",
    "trail run": "trail_run",
    "camp": "camping",
    "camping": "camping",
    "backpack": "backpacking",
    "backpacking": "backpacking",
    "road trip": "roadtrip",
    "road_trip": "roadtrip",
    "roadtrip": "roadtrip",
    "vacation": "vacation",
}

# Order entries within a day so multi-activity cells split consistently.
CATEGORY_ORDER = ["backpacking", "camping", "roadtrip", "vacation", "hiking", "trail_run", "road_run"]


def parse_manual_date(raw):
    raw = (raw or "").strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def add_garmin_activity(by_date, started_at, category, miles, gain_ft):
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)
    local_day = started_at.astimezone(LOCAL_TZ).date()
    entry = by_date[local_day.isoformat()].setdefault(category, {"mi": 0.0, "gain_ft": 0.0})
    entry["mi"] += miles
    entry["gain_ft"] += gain_ft


def read_garmin_csv(path, by_date):
    count = skipped = 0
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            category = GARMIN_MAP.get((row["activity_type"], row["activity_subtype"]))
            if not category:
                skipped += 1
                continue
            add_garmin_activity(
                by_date, datetime.fromisoformat(row["date"]), category,
                float(row["distance_mi"] or 0), float(row["elevation_gain_ft"] or 0),
            )
            count += 1
    return count, skipped


def read_garmin_fit(folder, by_date):
    try:
        from garmin_fit_sdk import Decoder, Stream
    except ImportError as exc:
        raise ValueError("install the FIT decoder with python -m pip install garmin-fit-sdk") from exc

    count = skipped = 0
    seen_files = set()
    for path in sorted(folder.iterdir()):
        if not path.is_file() or path.suffix.lower() != ".fit":
            continue
        payload = path.read_bytes()
        fingerprint = sha256(payload).digest()
        if fingerprint in seen_files:
            skipped += 1
            continue
        seen_files.add(fingerprint)
        messages, errors = Decoder(Stream.from_byte_array(bytearray(payload))).read()
        if errors:
            raise ValueError(f"could not decode {path.name}: {errors[0]}")

        sessions = messages.get("session_mesgs", [])
        if not sessions:
            skipped += 1
            continue
        # The notebook used the first session in each file.
        session = sessions[0]
        category = GARMIN_MAP.get((session.get("sport"), session.get("sub_sport")))
        if not category:
            skipped += 1
            continue
        started_at = session.get("start_time")
        if started_at is None:
            raise ValueError(f"activity in {path.name} is missing its start time")
        add_garmin_activity(
            by_date, started_at, category,
            (session.get("total_distance") or 0) / 1000 * 0.621371,
            (session.get("total_ascent") or 0) * 3.28084,
        )
        count += 1
    return count, skipped


def read_manual(path, by_date):
    count = skipped = 0
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f)
        if not {"date", "activity"}.issubset(rows.fieldnames or []):
            raise ValueError(f"{path.name} must have date and activity columns")
        for row in rows:
            start = parse_manual_date(row.get("date"))
            end = parse_manual_date(row.get("end_date")) or start
            category = MANUAL_ALIASES.get((row.get("activity") or "").strip().lower())
            if not start or not category or end < start:
                skipped += 1
                continue
            location = (row.get("location") or "").strip()
            # Drop placeholder locations like "," left in the sheet.
            if not any(ch.isalnum() for ch in location):
                location = ""
            day = start
            while day <= end:
                entry = by_date[day.isoformat()].setdefault(category, {})
                if location:
                    entry.setdefault("locations", set()).add(location)
                day += timedelta(days=1)
            count += 1
    return count, skipped


def to_json(by_date):
    out = {}
    for day in sorted(by_date):
        if date.fromisoformat(day) < START_DATE:
            continue
        entries = []
        for category in sorted(by_date[day], key=CATEGORY_ORDER.index):
            if category in HIDDEN_CATEGORIES:
                continue
            stats = by_date[day][category]
            entry = {"category": category}
            if stats.get("locations"):
                entry["location"] = "; ".join(sorted(stats["locations"]))
            if stats.get("mi"):
                entry["mi"] = round(stats["mi"], 1)
            if stats.get("gain_ft"):
                entry["gain_ft"] = round(stats["gain_ft"])
            entries.append(entry)
        if entries:
            out[day] = entries
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip())
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--fit-dir", type=Path, help="folder containing the full Garmin FIT archive")
    source.add_argument("--summary-csv", type=Path, help="use a Garmin summary CSV instead of FIT files")
    parser.add_argument("--manual-csv", type=Path, default=MANUAL_CSV, help="manual activity log")
    parser.add_argument("--output", type=Path, default=OUTPUT_JSON, help="destination for the generated JSON")
    args = parser.parse_args()

    by_date = defaultdict(dict)
    try:
        if args.summary_csv:
            garmin_source = args.summary_csv
            count, skipped = read_garmin_csv(garmin_source, by_date)
        else:
            garmin_source = args.fit_dir or GARMIN_FIT_DIR
            print("Reading Garmin FIT archive...", flush=True)
            count, skipped = read_garmin_fit(garmin_source, by_date)
        if not count:
            raise ValueError(f"no supported Garmin activities found in {garmin_source}")
        print(f"Garmin: {count} activities used, {skipped} skipped")

        count, skipped = read_manual(args.manual_csv, by_date)
        print(f"Manual log: {count} rows used, {skipped} skipped")

        data = to_json(by_date)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=args.output.parent) as temp_dir:
            temp = Path(temp_dir) / args.output.name
            temp.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
            temp.replace(args.output)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"error: {exc}\n")

    print(f"wrote {args.output} ({len(data)} days from {START_DATE})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
