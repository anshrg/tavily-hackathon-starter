"""Proposition explainer (owner: B).

Pipeline, per election:
  1. discover  Tavily search for the election's propositions -> Claude lists them (letter + title).
  2. gather    per proposition: Tavily search on official + local-news domains, with full page text.
  3. explain   Claude turns the sources into the Proposition schema, quoting its sources verbatim.
  4. verify    every quote is checked against the page text we actually fetched; unverifiable
               citations are dropped, and a field left with no citation becomes "not_found".

Run:
    uv run python -m pipeline.propositions                      # all props, default election
    uv run python -m pipeline.propositions --only prop-a        # one prop
    uv run python -m pipeline.propositions --list               # just discover
    uv run python -m pipeline.propositions --election-id 2027-05-01-special \
        --name "City of Austin Special Election, May 1, 2027" --date 2027-05-01   # any ballot
Results land in cache/<election_id>/propositions/<prop_id>.json (see pipeline/schema.py).
"""

from __future__ import annotations

import argparse
import json
import re
import sys

import anthropic
from dotenv import find_dotenv, load_dotenv
from pydantic import BaseModel, Field
from rich.console import Console
from tavily import TavilyClient

from pipeline.schema import (
    CACHE_DIR, Citation, CitedText, Election, Proposition, now, proposition_path, save, slug,
)

MODEL = "claude-opus-5-5"
console = Console()

# The election B covers by default: Austin's Nov 3, 2026 city propositions.
DEFAULT_ELECTION = {
    "id": "2026-11-03-general",
    "name": "City of Austin General Election, November 3, 2026",
    "date": "2026-11-03",
    "official_url": "https://votetravis.gov",
    "query": "City of Austin November 3 2026 ballot propositions list",
}

OFFICIAL_DOMAINS = ["austintexas.gov", "votetravis.gov", "traviscountytx.gov", "sos.state.tx.us"]
NEWS_DOMAINS = [
    "kut.org", "statesman.com", "communityimpact.com", "austinmonitor.com",
    "thedailytexan.com", "austin.culturemap.com", "texastribune.org", "austinchronicle.com",
    "ballotpedia.org", "vote411.org",
]
MAX_PAGE_CHARS = 25_000  # per source page; ballot pages are long, but the facts are near the top


# ---------- Claude output shapes (converted to pipeline.schema models after verification) ----------

class PropListing(BaseModel):
    letter: str = Field(description="Just the letter or number, e.g. 'A'")
    title: str = Field(description="Short neutral topic, e.g. 'Parks and recreation bond'")


class PropList(BaseModel):
    propositions: list[PropListing]


class Quote(BaseModel):
    source_index: int = Field(description="Index of the source in the SOURCES list")
    quote: str = Field(description="Exact sentence copied verbatim from that source")


class Field_(BaseModel):
    text: str | None = Field(description="Plain-English statement, or null if the sources do not say")
    quotes: list[Quote]


class PropDraft(BaseModel):
    official_text: str | None = Field(description="Ballot wording copied verbatim, or null if not in the sources")
    official_text_source_index: int | None
    plain_english: Field_
    yes_means: Field_
    no_means: Field_
    fiscal_impact: Field_
    supporters: Field_
    opponents: Field_


SYSTEM = """You explain local ballot propositions to ordinary Austin voters, strictly neutrally.

Rules:
- Use ONLY the numbered SOURCES provided. Never use outside knowledge, never guess.
- Every non-null field must be backed by 1-2 quotes copied EXACTLY (character for character) from a
  source, with that source's index. Quotes are short: one sentence or clause.
- If the sources do not say something, set text to null and quotes to [].
- Plain English: short sentences, everyday words, about an 8th-grade reading level. No jargon
  without explanation. State money in dollars.
- yes_means / no_means describe the concrete effect of each vote, not reasons to vote either way.
- supporters / opponents: name the groups or officials on record, as the sources state them.
  Do not characterize their motives.
- Never recommend a vote or say which side is better."""


# ---------- helpers ----------

def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[*_`#>\[\]]", "", s)  # markdown noise
    return re.sub(r"\s+", " ", s).strip().lower()


def search(tv: TavilyClient, query: str, domains: list[str], n: int) -> list[dict]:
    r = tv.search(query=query, search_depth="advanced", max_results=n,
                  include_domains=domains, include_raw_content="markdown")
    return [x for x in r.get("results", []) if x.get("raw_content") or x.get("content")]


def ask(client: anthropic.Anthropic, user: str, out: type[BaseModel]) -> BaseModel:
    resp = client.messages.parse(
        model=MODEL, max_tokens=16000, system=SYSTEM,
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": user}], output_format=out,
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined: {resp.stop_details}")
    return resp.parsed_output


# ---------- pipeline steps ----------

def discover(tv: TavilyClient, client: anthropic.Anthropic, election: dict) -> list[PropListing]:
    results = search(tv, election["query"], OFFICIAL_DOMAINS + NEWS_DOMAINS, 6)
    srcs = "\n\n".join(f"[{i}] {r['url']}\n{(r.get('raw_content') or r['content'])[:MAX_PAGE_CHARS]}"
                       for i, r in enumerate(results))
    found = ask(client, f"ELECTION: {election['name']}\n\nSOURCES:\n{srcs}\n\n"
                        "List every proposition on this election's ballot (letter + short neutral topic). "
                        "Only include ones the sources clearly place on this ballot.", PropList)
    return found.propositions


def gather(tv: TavilyClient, election: dict, p: PropListing) -> list[dict]:
    q = f"Austin {election['date'][:4]} Proposition {p.letter} {p.title}"
    seen, out = set(), []
    for r in search(tv, q + " ballot language", OFFICIAL_DOMAINS, 3) + search(tv, q, NEWS_DOMAINS, 5):
        if r["url"] not in seen:
            seen.add(r["url"])
            out.append(r)
    return out


def explain(client: anthropic.Anthropic, election: dict, p: PropListing, sources: list[dict]) -> Proposition:
    pages = [(r.get("raw_content") or r["content"])[:MAX_PAGE_CHARS] for r in sources]
    srcs = "\n\n".join(f"[{i}] {r['url']} — {r.get('title', '')}\n{pages[i]}" for i, r in enumerate(sources))
    d: PropDraft = ask(client, f"ELECTION: {election['name']}\nPROPOSITION {p.letter}: {p.title}\n\n"
                               f"SOURCES:\n{srcs}\n\nExplain this proposition. Ignore any other "
                               "propositions mentioned in the sources.", PropDraft)
    normed = [_norm(t) for t in pages]

    def verify(f: Field_) -> CitedText:
        cites = []
        for q in f.quotes:
            if 0 <= q.source_index < len(sources) and len(q.quote) > 15 and _norm(q.quote) in normed[q.source_index]:
                s = sources[q.source_index]
                cites.append(Citation(url=s["url"], title=s.get("title", ""), quote=q.quote))
        if f.text and cites:
            return CitedText(status="found", text=f.text, citations=cites)
        return CitedText()  # no verifiable source -> not_found, by design

    official = "Official ballot wording not found in sources."
    i = d.official_text_source_index
    if d.official_text and i is not None and 0 <= i < len(sources) and _norm(d.official_text)[:200] in normed[i]:
        official = d.official_text

    return Proposition(
        id=f"prop-{slug(p.letter)}", election_id=election["id"],
        title=f"Proposition {p.letter}: {p.title}", official_text=official,
        plain_english=verify(d.plain_english), yes_means=verify(d.yes_means), no_means=verify(d.no_means),
        fiscal_impact=verify(d.fiscal_impact), supporters=verify(d.supporters), opponents=verify(d.opponents),
        generated_at=now(),
    )


def write_election_index(election: dict, prop_ids: list[str]) -> None:
    """Create/merge cache/<id>/election.json so the UI can find our propositions (races untouched)."""
    path = CACHE_DIR / election["id"] / "election.json"
    e = (Election.model_validate_json(path.read_text()) if path.exists() else
         Election(id=election["id"], name=election["name"], date=election["date"],
                  official_url=election["official_url"]))
    e.proposition_ids = sorted(set(e.proposition_ids) | set(prop_ids))
    save(e, path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", help="Only this proposition id, e.g. prop-a")
    ap.add_argument("--list", action="store_true", help="Only discover and print the propositions")
    ap.add_argument("--election-id", help="e.g. 2027-05-01-special (default: Nov 2026 general)")
    ap.add_argument("--name", help="Election name, e.g. 'City of Austin Special Election, May 1, 2027'")
    ap.add_argument("--date", help="ISO date of the election")
    ap.add_argument("--query", help="Search query to find this ballot's propositions")
    ap.add_argument("--official-url", default="https://votetravis.gov")
    args = ap.parse_args()
    load_dotenv(find_dotenv())
    election = DEFAULT_ELECTION
    if args.election_id:
        if not (args.name and args.date):
            sys.exit("--election-id needs --name and --date too")
        election = {"id": args.election_id, "name": args.name, "date": args.date,
                    "official_url": args.official_url,
                    "query": args.query or f"{args.name} ballot propositions list"}
    tv, client = TavilyClient(), anthropic.Anthropic()

    console.print(f"[bold]Discovering propositions:[/] {election['name']}")
    props = discover(tv, client, election)
    for p in props:
        console.print(f"  • prop-{slug(p.letter)}  {p.title}")
    if args.list:
        return
    if args.only:
        props = [p for p in props if f"prop-{slug(p.letter)}" == args.only]
        if not props:
            sys.exit(f"{args.only} not found")

    done = []
    for p in props:
        console.print(f"\n[cyan]→ Proposition {p.letter}[/] gathering sources…")
        sources = gather(tv, election, p)
        for s in sources:
            console.print(f"  [dim]{s['url']}[/dim]")
        prop = explain(client, election, p, sources)
        path = save(prop, proposition_path(election["id"], prop.id))
        fields = ["plain_english", "yes_means", "no_means", "fiscal_impact", "supporters", "opponents"]
        found = sum(getattr(prop, f).status == "found" for f in fields)
        console.print(f"  [green]✓[/] {path.relative_to(CACHE_DIR.parent)}  ({found}/{len(fields)} fields cited)")
        done.append(prop.id)
    write_election_index(election, done)


if __name__ == "__main__":
    main()
