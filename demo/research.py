"""Tavily Research (tavily-research pattern): one call to Tavily's research endpoint with a
structured output_schema, as an independent cross-check of our own proposition explainer.

    uv run python -m demo.research --only prop-a
"""
from __future__ import annotations

import argparse
import json
import time

from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

from pipeline.schema import CACHE_DIR, load_proposition

EID = "2026-11-03-general"
SCHEMA = {
    "properties": {
        "plain_english": {"type": "string", "description": "What the measure does, in plain English"},
        "yes_means": {"type": "string", "description": "What a YES vote means"},
        "no_means": {"type": "string", "description": "What a NO vote means"},
        "fiscal_impact": {"type": "string", "description": "Cost or tax impact, with figures if published"},
        "supporters": {"type": "string", "description": "Groups or officials supporting it on the record, or 'none found'"},
        "opponents": {"type": "string", "description": "Groups or officials opposing it on the record, or 'none found'"},
    },
    "required": ["plain_english", "yes_means", "no_means", "fiscal_impact"],
}


def main() -> None:
    load_dotenv(find_dotenv())
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="prop-a")
    ap.add_argument("--model", default="mini", choices=["mini", "pro", "auto"])
    args = ap.parse_args()
    p = load_proposition(EID, args.only)
    tv = TavilyClient()
    task = tv.research(
        input=f"City of Austin, Texas, November 3 2026 election, {p.title}. Official ballot wording: "
              f"{p.official_text.text if hasattr(p.official_text, 'text') else p.official_text}. "
              "Explain it neutrally for voters. Do not recommend a vote.",
        model=args.model, output_schema=SCHEMA)
    rid = task["request_id"]
    print(f"Tavily research started ({args.model}): {rid}")
    while (res := tv.get_research(rid))["status"] not in ("completed", "failed"):
        time.sleep(5)
    out = CACHE_DIR / EID / "research" / f"{args.only}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2))
    print(json.dumps(res.get("content"), indent=2)[:3000])
    print(f"{len(res.get('sources', []))} sources -> {out}")


if __name__ == "__main__":
    main()
