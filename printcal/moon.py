"""Moon phase dates from the USNO data stored in data/moon/ (no network at build time).

The files are the unmodified answers of https://aa.usno.navy.mil/api/moon/phases/year?year=YYYY
(documented at https://aa.usno.navy.mil/data/api). Their times are UT1, so each instant is
converted to the calendar's time zone before it is assigned to a date."""
import datetime as dt
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import ROOT, Problem

DEFAULT_TIMEZONE = "America/New_York"
PHASES = ("New Moon", "First Quarter", "Full Moon", "Last Quarter")


def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
        raise Problem(f"moon_timezone: '{name}' is not an IANA time zone such as {DEFAULT_TIMEZONE}")


def phase_map(first, last, timezone=DEFAULT_TIMEZONE, folder=ROOT / "data" / "moon"):
    """local date -> phase name for first..last inclusive. Every needed year must be stored."""
    tz = zone(timezone)
    # A local date can fall on the UT day before or after it.
    years = range((first - dt.timedelta(days=1)).year, (last + dt.timedelta(days=1)).year + 1)
    missing = [y for y in years if not (folder / f"{y}.json").is_file()]
    if missing:
        raise Problem([f"moon_phases: no data/moon/{y}.json; fetch it from "
                       f"https://aa.usno.navy.mil/api/moon/phases/year?year={y}" for y in missing])
    out = {}
    for year in years:
        rows = json.loads((folder / f"{year}.json").read_text())["phasedata"]
        # About 49 phases a year; far fewer means a truncated file.
        if len(rows) < 48 or any(r["year"] != year or r["phase"] not in PHASES for r in rows):
            raise Problem(f"moon_phases: data/moon/{year}.json is not a full year of USNO phases")
        for row in rows:
            hour, minute = map(int, row["time"].split(":"))
            instant = dt.datetime(row["year"], row["month"], row["day"], hour, minute, tzinfo=dt.timezone.utc)
            day = instant.astimezone(tz).date()
            if first <= day <= last:
                out[day] = row["phase"]
    return out
