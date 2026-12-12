"""Candidate pipeline for the Austin Ballot Decoder (owner: A).

Two steps, both writing through pipeline.schema:
  1. discover: official sources (votetravis.gov, austintexas.gov) -> races + candidate names
               -> cache/<election_id>/election.json
  2. enrich:   one candidate -> fixed Tavily searches (same queries for everyone)
               -> Claude structured output -> quote check -> cache/<election_id>/candidates/<id>.json

Neutrality is enforced in code, not just in the prompt:
  * every candidate gets the exact same query templates and source domains;
  * a citation survives only if its URL was in the evidence we gave Claude AND its quote really
    appears in that evidence; a field with no surviving citation becomes CitedText(not_found).

Run:
    uv run python -m pipeline.candidates discover [--election 2026-12-12-runoff]
    uv run python -m pipeline.candidates enrich "Jane Doe" --race council-d7
    uv run python -m pipeline.candidates enrich-all     # every candidate in election.json
    uv run python -m pipeline.candidates all            # discover, then enrich every candidate
Raw Tavily responses are cached in cache/_dev/ so re-runs don't spend credits (--fresh to bypass).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

from anthropic import Anthropic
from dotenv import find_dotenv, load_dotenv
from pydantic import BaseModel, Field
from tavily import TavilyClient

from pipeline.schema import (
    CACHE_DIR, ISSUES, Candidate, Citation, CitedText, Election, Race, Stance,
    candidate_path, load_election, now, save, slug,
)

MODEL = "claude-sonnet-5-5"  # team default (PLAN.md)
DEFAULT_ELECTION = "2026-12-12-runoff"
ELECTION_META = {
    "2026-12-12-runoff": {
        "name": "City of Austin / Travis County Joint Runoff Election",
        "date": "2026-12-12",
        "official_url": "https://votetravis.gov/current-election-information/current-election",
        "notice_url": "https://votetravis.gov/wp-content/uploads/CoA_Notice-of-Election.pdf",
    },
}
OFFICIAL_DOMAINS = ["votetravis.gov", "austintexas.gov", "traviscountytx.gov"]
# Same source list for every candidate (neutrality rule: same source types for everyone).
NEWS_DOMAINS = [
    "kut.org", "austinmonitor.com", "statesman.com", "communityimpact.com", "vote411.org",
    "austinchronicle.com", "texastribune.org", "ballotpedia.org",
    "kxan.com", "kvue.com", "cbsaustin.com", "fox7austin.com",  # Austin TV newsrooms
]
NOT_CAMPAIGN_SITES = ["instagram.com", "facebook.com", "x.com", "twitter.com", "youtube.com", "linkedin.com",
                      "actblue.com", "branch.vote", "playpotus.com", "texasforwardparty.org"]
SITE_PAGES = 8  # campaign-site pages read per candidate (same cap for everyone)
ISSUE_QUERY = {
    "housing": "housing zoning land development code",
    "homelessness": "homelessness",
    "transit": "transit Project Connect light rail",
    "public_safety": "public safety police",
    "affordability": "taxes budget affordability",
}
DEV_CACHE = CACHE_DIR / "_dev"
MAX_EVIDENCE_CHARS = 1500  # per search result, keeps the Claude prompt small


# ---------- Tavily, with an on-disk cache ----------

_tavily: TavilyClient | None = None
FRESH = False


def _cached(kind: str, params: dict, call) -> dict:
    key = hashlib.sha1(json.dumps([kind, params], sort_keys=True).encode()).hexdigest()[:16]
    path = DEV_CACHE / f"{kind}-{key}.json"
    if path.exists() and not FRESH:
        return json.loads(path.read_text(encoding="utf-8"))
    result = call(**params)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def search(query: str, domains: list[str], max_results: int = 5) -> list[dict]:
    global _tavily
    _tavily = _tavily or TavilyClient()
    params = {"query": query, "search_depth": "advanced", "max_results": max_results,
              "chunks_per_source": 3, "include_domains": domains}
    try:
        return _cached("search", params, _tavily.search).get("results", [])
    except Exception as exc:  # one failed query should not sink the whole record
        print(f"  ! search failed ({query!r}): {exc}", file=sys.stderr)
        return []


def extract(urls: list[str], query: str | None = None) -> list[dict]:
    global _tavily
    _tavily = _tavily or TavilyClient()
    params: dict = {"urls": urls, "extract_depth": "advanced"}
    if query:
        params |= {"query": query, "chunks_per_source": 5}
    try:
        return _cached("extract", params, _tavily.extract).get("results", [])
    except Exception as exc:
        print(f"  ! extract failed ({urls}): {exc}", file=sys.stderr)
        return []


def crawl(url: str, instructions: str) -> list[dict]:
    """Read a campaign site beyond its home page (issues, priorities, endorsements pages)."""
    global _tavily
    _tavily = _tavily or TavilyClient()
    params = {"url": url, "instructions": instructions, "max_depth": 2, "limit": SITE_PAGES,
              "extract_depth": "advanced", "allow_external": False}
    try:
        return _cached("crawl", params, _tavily.crawl).get("results", [])[:SITE_PAGES]
    except Exception as exc:
        print(f"  ! crawl failed ({url}): {exc}", file=sys.stderr)
        return []


# ---------- Claude structured output ----------

_claude: Anthropic | None = None


def ask_json(system: str, prompt: str, schema: type[BaseModel]) -> BaseModel:
    global _claude
    _claude = _claude or Anthropic()
    response = _claude.messages.parse(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": prompt}],
        output_format=schema,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined: {response.stop_details}")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise RuntimeError(f"No structured output (stop_reason={response.stop_reason})")
    return response.parsed_output


# LLM-facing shapes. Kept flat and all-required for structured outputs; converted to schema.py models below.
class LLMCitation(BaseModel):
    source_id: int = Field(description="The [n] number of the evidence item.")
    quote: str = Field(description="Short verbatim excerpt (under 300 chars) copied exactly from that evidence item.")


class LLMField(BaseModel):
    found: bool
    text: str = Field(description="Neutral plain-English summary, 1-3 sentences. Empty string if not found.")
    citations: list[LLMCitation]


class LLMStance(BaseModel):
    issue: str = Field(description="One of: " + ", ".join(ISSUES))
    position: LLMField


class LLMCandidate(BaseModel):
    website: str = Field(description="Official campaign website URL if it appears in the evidence, else empty string.")
    background: LLMField
    stances: list[LLMStance]
    endorsements: LLMField


class LLMRace(BaseModel):
    id: str = Field(description="Short slug, e.g. 'mayor', 'council-d7'.")
    office: str = Field(description="Office as written on the ballot, e.g. 'Austin City Council, District 7'.")
    candidates: list[str] = Field(description="Candidate names exactly as listed on the ballot.")
    source_id: int
    quote: str = Field(description="Verbatim excerpt from that source naming the race or candidates.")


class LLMBallot(BaseModel):
    races: list[LLMRace]


# ---------- evidence handling and citation checks ----------

def cid(name: str) -> str:
    """Candidate id: schema.slug on an accent-stripped name ('José' -> 'jose', not 'jos')."""
    return slug(unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode())


def _norm(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def build_evidence(results: list[dict]) -> list[dict]:
    """Deduplicate by URL, merging chunks; returns [{id, url, title, content}]."""
    by_url: dict[str, dict] = {}
    for r in results:
        url, content = r.get("url"), (r.get("content") or r.get("raw_content") or "").strip()
        if not url or not content:
            continue
        item = by_url.setdefault(url, {"url": url, "title": r.get("title", ""), "content": ""})
        if content not in item["content"]:
            item["content"] = (item["content"] + "\n" + content).strip()[: MAX_EVIDENCE_CHARS * 3]
    return [{"id": i + 1, **v} for i, v in enumerate(by_url.values())]


def render_evidence(evidence: list[dict]) -> str:
    return "\n\n".join(
        f"[{e['id']}] {e['title']}\nURL: {e['url']}\n{e['content']}" for e in evidence
    )


def verified_citation(source_id: int, quote: str, evidence: list[dict]) -> Citation | None:
    """Keep a citation only if the source exists and the quote is really in it."""
    src = next((e for e in evidence if e["id"] == source_id), None)
    quote = quote.strip().strip('"')
    if not src or len(_norm(quote)) < 8 or _norm(quote) not in _norm(src["content"]):
        return None
    return Citation(url=src["url"], title=src["title"], quote=quote)


def to_cited(field: LLMField, evidence: list[dict]) -> CitedText:
    cites = [c for x in field.citations if (c := verified_citation(x.source_id, x.quote, evidence))]
    if not field.found or not field.text.strip() or not cites:
        return CitedText()  # not_found: no verified source -> no claim
    return CitedText(status="found", text=field.text.strip(), citations=cites)


# ---------- 1. discover ----------

DISCOVER_SYSTEM = (
    "You list the City of Austin races (mayor and city council) on a ballot. Use only the evidence "
    "provided; never add candidates from memory. Skip other jurisdictions (other cities, county, "
    "school districts) and propositions. WARNING: the consolidated sample-ballot PDF is laid out in "
    "side-by-side columns, so its extracted text interleaves names from different contests (for "
    "example an Austin district next to another city's council place). Do not assign names to a race "
    "from the PDF's text order alone: a candidate belongs to a race only if the city ordinance or news "
    "coverage in the evidence explicitly connects that name to that race. For each race, cite the "
    "evidence item that names the candidates of that race most clearly (prefer news text over the PDF)."
)


def _sources_naming(name: str, evidence: list[dict]) -> int:
    last = _norm(name.split()[-1])
    return sum(last in _norm(e["content"]) for e in evidence)


def discover(election_id: str = DEFAULT_ELECTION) -> Election:
    meta = ELECTION_META.get(election_id)
    if not meta:
        sys.exit(f"Unknown election {election_id!r}; add it to ELECTION_META first.")
    print(f"Discovering races for {election_id} ...")
    results = extract([meta["notice_url"], meta["official_url"]],
                      query="runoff election offices and candidates")
    for q in ("runoff election candidates City of Austin council mayor December 2026",
              "Travis County joint runoff election December 12 2026 sample ballot"):
        results += search(q, OFFICIAL_DOMAINS)
    # News coverage disambiguates the multi-column ballot PDF (which candidate is in which race).
    results += search(f"Austin City Council runoff {meta['date']} candidates District", NEWS_DOMAINS, max_results=8)
    evidence = build_evidence(results)
    if not evidence:
        sys.exit("No official evidence found; check TAVILY_API_KEY and the URLs in ELECTION_META.")

    ballot: LLMBallot = ask_json(
        DISCOVER_SYSTEM,
        f"Election: {meta['name']} on {meta['date']}.\n\nEvidence:\n{render_evidence(evidence)}\n\n"
        "List the City of Austin races and their candidates on this ballot.",
        LLMBallot,
    )
    races = []
    for r in ballot.races:
        names = [n.strip() for n in r.candidates if n.strip()]
        if not names:
            continue
        src = verified_citation(r.source_id, r.quote, evidence)
        if src is None:
            print(f"  ! {r.office}: source quote not verified, keeping race but flag for D to check")
        for n in names:  # a real runoff candidate shows up in more than one source
            if _sources_naming(n, evidence) < 2:
                print(f"  ! UNCONFIRMED: {n} ({r.office}) appears in <2 sources; check before demo")
        race_id = slug(r.id) or slug(r.office)
        races.append(Race(id=race_id, office=r.office, candidate_ids=[cid(n) for n in names],
                          candidate_names=names, source=src))

    # Keep B's proposition ids if election.json already exists.
    path = CACHE_DIR / election_id / "election.json"
    prop_ids = load_election(election_id).proposition_ids if path.exists() else []
    election = Election(id=election_id, name=meta["name"], date=meta["date"],
                        official_url=meta["official_url"], races=races, proposition_ids=prop_ids)
    save(election, path)
    for race in races:
        print(f"  {race.office}: {', '.join(race.candidate_names)}")
    print(f"wrote {path}")
    return election


# ---------- 2. enrich ----------

ENRICH_SYSTEM = (
    "You build a neutral voter-guide record for one local candidate from the evidence provided. "
    "Rules: use only the evidence; never use memory. Describe what the candidate has said or done, "
    "attributed to them ('X says...', 'X supports...'). No adjectives that praise or criticize, no "
    "comparison to other candidates, no predictions, no recommendations. Every found field needs at "
    "least one citation whose quote is copied character-for-character from the cited evidence item. "
    "If the evidence does not clearly state the candidate's own position on an issue, set found=false, "
    "text='' and citations=[]. Make sure the evidence is about this candidate in this race, not "
    "someone with the same name. Return exactly one stance per issue id, in this order: "
    + ", ".join(ISSUES) + "."
)


def enrich(election_id: str, race_id: str, name: str, office: str = "") -> Candidate:
    print(f"Enriching {name} ({race_id}) ...")
    who = f'"{name}" Austin {office or "City Council"}'
    queries = {
        "background": f"{who} candidate background biography",
        "endorsements": f"{who} endorsements endorsed by",
        **{issue: f"{who} {ISSUE_QUERY[issue]} position" for issue in ISSUES},
    }
    results, searched = [], []
    for q in queries.values():
        results += search(q, NEWS_DOMAINS)
        searched.append(q)
    # The candidate's own site is a primary source; find it the same way for everyone.
    site_q = f"{who} campaign website"
    searched.append(site_q)
    site_hits = search(site_q, [], max_results=5)
    own = [r["url"] for r in site_hits if _looks_like_campaign_site(r, name)][:1]
    if own:
        # Crawl the whole site (issue and endorsement pages are usually separate), same cap for everyone;
        # fall back to the single page if crawl returns nothing.
        pages = crawl(own[0], "Pages about the candidate's issues, priorities, platform, background and "
                              "endorsements")
        for pg in pages:
            pg["title"] = pg.get("title") or f"{name} campaign site: {urlparse(pg['url']).path or '/'}"
        results += pages or extract(own, query=" ".join(ISSUE_QUERY.values()))
        searched.append(f"crawl {own[0]} ({len(pages)} pages)" if pages else own[0])
    # League of Women Voters questionnaire (VOTE411): every candidate gets the same questions.
    v_q = f'"{name}" Austin City Council candidate questionnaire'
    searched.append(f"{v_q} (vote411.org)")
    v_hits = [r["url"] for r in search(v_q, ["vote411.org"], max_results=3)]
    if v_hits:
        results += extract(v_hits[:2], query=f"{name} " + " ".join(ISSUE_QUERY.values()))
        searched += v_hits[:2]

    evidence = build_evidence(results)
    print(f"  {len(searched)} queries, {len(evidence)} unique sources")
    llm: LLMCandidate = ask_json(
        ENRICH_SYSTEM,
        f"Candidate: {name}\nRace: {office or race_id}, {election_id}\n"
        f"Issues: {json.dumps(ISSUES)}\n\nEvidence:\n{render_evidence(evidence)}",
        LLMCandidate,
    )
    by_issue = {s.issue: s.position for s in llm.stances}
    stances = [Stance(issue=i, position=to_cited(by_issue[i], evidence) if i in by_issue else CitedText())
               for i in ISSUES]
    # Only accept a website we actually saw, never one Claude made up.
    claimed = llm.website.strip().rstrip("/")
    seen = claimed and any(e["url"].startswith(claimed) for e in evidence)
    website = own[0] if own else (claimed if seen else None)
    cand = Candidate(
        id=cid(name), name=name, race_id=race_id,
        website=website,
        background=to_cited(llm.background, evidence),
        stances=stances,
        endorsements=to_cited(llm.endorsements, evidence),
        sources_searched=searched,
        generated_at=now(),
    )
    path = save(cand, candidate_path(election_id, cand.id))
    found = sum(s.position.status == "found" for s in stances)
    print(f"  {found}/{len(ISSUES)} stances found -> {path}")
    return cand


def _looks_like_campaign_site(result: dict, name: str) -> bool:
    """Campaign sites put the candidate's first or last name in the domain (ryanalter.com, nehaforatx.com),
    not the path. Social networks, donation pages and voter-guide aggregators are not campaign sites."""
    host = urlparse(result.get("url", "")).hostname or ""
    parts = cid(name).split("-")
    names = {_norm(t) for t in (parts[0], parts[-1]) if len(t) >= 4}
    return (bool(host) and any(n in host.replace("-", "") for n in names)
            and not any(host == d or host.endswith("." + d) for d in NEWS_DOMAINS + NOT_CAMPAIGN_SITES))


def enrich_all(election_id: str) -> None:
    election = load_election(election_id)
    for race in election.races:
        names = race.candidate_names or [c.replace("-", " ").title() for c in race.candidate_ids]
        for name in names:
            try:
                enrich(election_id, race.id, name, race.office)
            except Exception as exc:
                print(f"  ! {name}: {exc}", file=sys.stderr)


# ---------- CLI ----------

def main() -> None:
    global FRESH
    p = argparse.ArgumentParser(description="Austin Ballot Decoder: candidate pipeline (A)")
    p.add_argument("step", choices=["discover", "enrich", "enrich-all", "all"])
    p.add_argument("name", nargs="?", help="Candidate name (enrich only)")
    p.add_argument("--election", default=DEFAULT_ELECTION)
    p.add_argument("--race", help="Race id, e.g. council-d7 (enrich only)")
    p.add_argument("--office", default="", help="Office label to sharpen searches (enrich only)")
    p.add_argument("--fresh", action="store_true", help="Ignore cached Tavily responses")
    args = p.parse_args()
    FRESH = args.fresh

    load_dotenv(find_dotenv())
    started = time.time()
    if args.step == "discover":
        discover(args.election)
    elif args.step == "enrich":
        if not args.name or not args.race:
            p.error("enrich needs a candidate name and --race")
        enrich(args.election, args.race, args.name, args.office)
    elif args.step == "enrich-all":
        enrich_all(args.election)
    else:
        discover(args.election)
        enrich_all(args.election)
    print(f"done in {time.time() - started:.0f}s")


if __name__ == "__main__":
    main()
