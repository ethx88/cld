"""Month grids and holidays, plus an independent second implementation used to check them."""
import calendar
import datetime as dt
import json

from . import ROOT, Problem

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTH_NAMES = [calendar.month_name[i] for i in range(1, 13)]


def month_of(year, start_month, index):
    """The (year, month) shown in slot `index` (0..11) of a calendar."""
    carry, month = divmod(start_month - 1 + index, 12)
    return year + carry, month + 1


def date_span(data):
    """Informational coverage of validated one-off events in effective month slots."""
    months = [month_of(data["year"], data["start_month"], i) for i in range(12)]
    outside = []
    for i, event in enumerate(data["events"]):
        text = event["date"]
        if len(text) == 10:  # validated dates; MM-DD repeats and is not reported
            day = dt.date.fromisoformat(text)
            if text == day.isoformat() and (day.year, day.month) not in months:
                outside.append({"index": i, "date": text})
    first, last = months[0], months[-1]
    return {"first_month": f"{first[0]:04d}-{first[1]:02d}",
            "last_month": f"{last[0]:04d}-{last[1]:02d}",
            "outside_one_off_events": outside}


def easter(year):
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month = (h + l - 7 * m + 90) // 25
    return dt.date(year, month, (h + l - 7 * m + 33 * month + 19) % 32)


def load_holidays(names):
    out = []
    for name in names:
        path = ROOT / "data" / "holidays" / f"{name}.json"
        if not path.is_file():
            raise Problem(f"holidays: no list named '{name}' in data/holidays/")
        out += json.loads(path.read_text())["holidays"]
    return out


def date_of(rule, year):
    kind = rule["rule"]
    if kind == "fixed":
        return dt.date(year, rule["month"], rule["day"])
    if kind == "easter":
        return easter(year) + dt.timedelta(days=rule["offset"])
    wd = WEEKDAYS.index(rule["weekday"])
    if kind == "nth":
        first = dt.date(year, rule["month"], 1)
        return first + dt.timedelta(days=(wd - first.weekday()) % 7 + 7 * (rule["n"] - 1))
    if kind == "last":
        last = dt.date(year, rule["month"], calendar.monthrange(year, rule["month"])[1])
        return last - dt.timedelta(days=(last.weekday() - wd) % 7)
    raise Problem(f"holidays: unknown rule '{kind}'")


def holiday_map(rules, years):
    """date -> labels. Weekend federal holidays also get an '(observed)' weekday."""
    out = {}
    wanted = range(min(years) - 1, max(years) + 2)
    for year in wanted:
        for rule in rules:
            day = date_of(rule, year)
            label = rule.get("label", rule["name"])
            out.setdefault(day, []).append(label)
            if rule.get("observed") and day.weekday() >= 5:
                moved = day + dt.timedelta(days=-1 if day.weekday() == 5 else 1)
                out.setdefault(moved, []).append(f"{label} (observed)")
    return out


def event_map(events, years):
    """Set-file events: 'MM-DD' repeats every year, 'YYYY-MM-DD' happens once."""
    out = {}
    for event in events:
        text = event["date"]
        for year in years:
            full = text if len(text) == 10 else f"{year}-{text}"
            try:
                day = dt.date.fromisoformat(full)
            except ValueError:
                if len(text) == 5 and text == "02-29":
                    continue
                raise Problem(f"events: '{text}' is not a date (MM-DD or YYYY-MM-DD)")
            if day.year == year and event["label"] not in out.get(day, []):
                out.setdefault(day, []).append(event["label"])
    return out


def month_weeks(year, month, week_start):
    first = 6 if week_start == "sunday" else 0
    return calendar.Calendar(first).monthdayscalendar(year, month)


# ---- Independent check: no calendar/datetime arithmetic shared with the code above. ----

def zeller(year, month, day):
    """0 = Monday."""
    if month < 3:
        month, year = month + 12, year - 1
    h = (day + 13 * (month + 1) // 5 + year + year // 4 - year // 100 + year // 400) % 7
    return (h + 5) % 7


def month_length(year, month):
    if month == 2:
        return 29 if (year % 4 == 0 and year % 100 != 0) or year % 400 == 0 else 28
    return 30 if month in (4, 6, 9, 11) else 31


def matches(rule, year, month, day):
    kind = rule["rule"]
    if kind == "fixed":
        return (month, day) == (rule["month"], rule["day"])
    if kind == "easter":
        # Gauss/Anonymous Gregorian algorithm, a different formulation from easter().
        a = year % 19
        b, c = divmod(year, 100)
        h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
        l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
        m = (a + 11 * h + 22 * l) // 451
        em, ed = divmod(h + l - 7 * m + 114, 31)
        ed += 1 + rule["offset"]
        while ed > month_length(year, em):
            ed, em = ed - month_length(year, em), em + 1
        while ed < 1:
            em -= 1
            ed += month_length(year, em)
        return (month, day) == (em, ed)
    if month != rule["month"] or zeller(year, month, day) != WEEKDAYS.index(rule["weekday"]):
        return False
    if kind == "nth":
        return (day - 1) // 7 + 1 == rule["n"]
    return day + 7 > month_length(year, month)


def expected_labels(rules, events, year, month, day):
    want = []
    for rule in rules:
        label = rule.get("label", rule["name"])
        if matches(rule, year, month, day):
            want.append(label)
        if rule.get("observed"):
            wd = zeller(year, month, day)
            if wd == 4:  # Friday: is tomorrow (Saturday) the holiday?
                y, m, d = year, month, day + 1
                if d > month_length(y, m):
                    y, m, d = (y + 1, 1, 1) if m == 12 else (y, m + 1, 1)
            elif wd == 0:  # Monday: was yesterday (Sunday) the holiday?
                y, m, d = year, month, day - 1
                if d < 1:
                    y, m = (y - 1, 12) if m == 1 else (y, m - 1)
                    d = month_length(y, m)
            else:
                continue
            if matches(rule, y, m, d):
                want.append(f"{label} (observed)")
    for event in events:
        if event["date"] in (f"{month:02d}-{day:02d}", f"{year}-{month:02d}-{day:02d}") and event["label"] not in want:
            want.append(event["label"])
    return want


def check_cells(cells, year, month, week_start, rules, events):
    """cells: [{row, col, day, labels}] as actually drawn. Returns findings."""
    bad = []
    where = f"{year}-{month:02d}"
    days = sorted(c["day"] for c in cells)
    if days != list(range(1, month_length(year, month) + 1)):
        bad.append(f"{where}: days drawn are {days}")
    offset = 1 if week_start == "sunday" else 0
    lead = (zeller(year, month, 1) + offset) % 7
    for cell in cells:
        d = cell["day"]
        row, col = divmod(lead + d - 1, 7)
        if (cell["row"], cell["col"]) != (row, col):
            bad.append(f"{where}-{d:02d}: drawn at row {cell['row']} col {cell['col']}, expected {row},{col}")
        want = expected_labels(rules, events, year, month, d)
        if sorted(cell["labels"]) != sorted(want):
            bad.append(f"{where}-{d:02d}: labels {cell['labels']}, expected {want}")
    return bad
