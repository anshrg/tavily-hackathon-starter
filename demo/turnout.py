"""Live runoff turnout from Travis County Elections' public widget (owner: Z).

Source: https://updates.electionlink.net/widgets/travistx/<election date>/ (unofficial turnout,
refreshed by the county through the day). We read three CSVs the widget itself publishes:
  EarlyVotingTable.csv       votes by day (early vote, provisional, election day)
  TurnoutByPrecinctTable.csv registered voters + votes per precinct (summed for the total)
  CheckinsPerHourTable.csv   check-ins per hour, per day
Each live fetch goes to cache/<eid>/turnout.live.json (git-ignored); the committed turnout.json is the
offline backup, refreshed only with --save.

Run: uv run python -m demo.turnout          # fetch now
     uv run python -m demo.turnout --save   # also refresh the committed backup
"""

from __future__ import annotations

import csv
import io
import json
import re
import urllib.request

from pipeline.schema import CACHE_DIR

BASE = "https://updates.electionlink.net/widgets/travistx/{date}/"
PAGE = BASE + "EarlyVotingTable.html"


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "ballot-decoder-hackathon"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return r.read().decode("utf-8-sig", errors="replace")


def _int(s: str) -> int:
    return int(re.sub(r"[^\d]", "", s) or 0)


def fetch(date: str) -> dict:
    """date: 'YYYY-MM-DD' (the election date)."""
    base = BASE.format(date=date)
    from concurrent.futures import ThreadPoolExecutor
    names = ["EarlyVotingTable.csv", "TurnoutByPrecinctTable.csv", "CheckinsPerHourTable.csv"]
    with ThreadPoolExecutor(3) as ex:
        day_text, prec_text, hour_text = ex.map(lambda n: _get(base + n), names)
    by_day = []
    for row in csv.reader(io.StringIO(day_text)):
        if row and re.match(r"\d+/\d+", row[0]):
            by_day.append({"day": row[0], "early": _int(row[1]), "election_day": _int(row[3]), "total": _int(row[4])})

    m = re.search(r"AS OF (.+?)\s*$", prec_text.splitlines()[0])
    refreshed = re.sub(r"\b(Am|Pm)\b", lambda x: x.group(1).upper(), m.group(1).title()) if m else ""
    registered = voted_precincts = precincts = 0
    for row in csv.reader(io.StringIO(prec_text)):
        if len(row) >= 5 and row[0].strip().isdigit():
            precincts += 1
            registered += _int(row[1])
            voted_precincts += _int(row[2]) + _int(row[3]) + _int(row[4])

    hours: dict[str, list[dict]] = {}
    day = None
    for line in hour_text.splitlines():
        line = line.strip()
        if re.fullmatch(r"\d{2}/\d{2}/\d{4}", line):
            day = line
            hours[day] = []
        elif day and re.match(r"\d{1,2}(:\d{2})? [AP]M - ", line):
            label, n = line.rsplit(",", 1)
            hours[day].append({"hour": label.split(" - ")[0], "checkins": _int(n)})
    y, mo, d = date.split("-")
    today = hours.get(f"{mo}/{d}/{y}", [])
    while today and today[-1]["checkins"] == 0:  # hours that haven't happened yet
        today.pop()
    if today and today[-1]["checkins"] < 0.5 * max(h["checkins"] for h in today):
        today[-1]["hour"] += " (so far)"  # the current hour is still in progress

    total = sum(r["total"] for r in by_day)
    return {"date": date, "refreshed": refreshed, "by_day": by_day, "total": total,
            "registered": registered, "precincts": precincts, "today_hourly": today,
            "source": PAGE.format(date=date)}


def snapshot_path(eid: str):
    """Committed offline backup. Refresh it on purpose with `python -m demo.turnout --save`."""
    return CACHE_DIR / eid / "turnout.json"


def live_path(eid: str):
    """Latest live fetch. Git-ignored, so running the app never leaves a changed file behind."""
    return CACHE_DIR / eid / "turnout.live.json"


def live_or_cached(eid: str, date: str) -> tuple[dict | None, bool]:
    """(data, is_live). Falls back to the last saved snapshot if the county site is unreachable."""
    try:
        data = fetch(date)
        if data["total"]:
            live_path(eid).write_text(json.dumps(data, indent=2) + "\n")
            return data, True
    except Exception:
        pass
    for p in (live_path(eid), snapshot_path(eid)):
        if p.exists():
            return json.loads(p.read_text()), False
    return None, False


if __name__ == "__main__":
    import sys

    d, live = live_or_cached("2026-12-12-runoff", "2026-12-12")
    if live and "--save" in sys.argv:
        snapshot_path("2026-12-12-runoff").write_text(json.dumps(d, indent=2) + "\n")
    print("live" if live else "cached", json.dumps({k: v for k, v in (d or {}).items() if k != "today_hourly"})[:600])
