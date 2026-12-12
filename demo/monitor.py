"""Election-day news monitor (tavily-monitor pattern): hourly Tavily search per runoff race, diffed
against a saved baseline, so only coverage that is NEW since the last check is reported.

    uv run python -m demo.monitor            # one check (first run saves the baseline)
    uv run python -m demo.monitor --every 60 # keep checking every 60 minutes
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

from pipeline.propositions import NEWS_DOMAINS
from pipeline.schema import CACHE_DIR, load_election

EID = "2026-12-12-runoff"


def check(tv: TavilyClient, every_min: int) -> None:
    election = load_election(EID)
    path = CACHE_DIR / EID / "monitor" / "baseline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    base = json.loads(path.read_text()) if path.exists() else {"seen": {}, "checks": []}
    new_total = 0
    for race in election.races:
        q = f"{race.office} runoff {' '.join(race.candidate_names)}"
        r = tv.search(query=q, search_depth="advanced", max_results=8, include_domains=NEWS_DOMAINS,
                      time_range="week", max_age_hours=max(1, every_min // 60))
        seen = base["seen"].setdefault(race.id, {})
        new = [x for x in r.get("results", []) if x["url"] not in seen]
        for x in new:
            seen[x["url"]] = {"title": x.get("title", ""), "first_seen": datetime.now().isoformat(timespec="seconds")}
        new_total += len(new)
        print(f"{race.office}: {len(new)} new" + "".join(f"\n  + {x.get('title','')}  {x['url']}" for x in new))
    base["checks"].append({"at": datetime.now().isoformat(timespec="seconds"), "new": new_total})
    path.write_text(json.dumps(base, indent=2))
    print(f"-> {new_total} new item(s); baseline saved to {path}")


def main() -> None:
    load_dotenv(find_dotenv())
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=0, help="Repeat every N minutes (0 = run once)")
    args = ap.parse_args()
    tv = TavilyClient()
    while True:
        check(tv, args.every or 60)
        if not args.every:
            break
        time.sleep(args.every * 60)


if __name__ == "__main__":
    main()
