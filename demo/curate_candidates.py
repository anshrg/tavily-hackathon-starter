"""Curate the runoff candidate records after the accuracy/neutrality audit (owner: D).

Post-processes A's generated records in cache/2026-12-12-runoff/candidates/ (re-run after A regenerates):
  1. Endorsements: rebuilt for ALL six candidates from ONE source that lists each campaign's endorsements
     in the same format (the Statesman runoff-endorsements article), so no candidate gets more or fewer
     because of uneven sourcing. Newspaper editorial-board picks and voter-guide picks are excluded.
  2. Occupation: each candidate's background gets their role as described in that same article.
  3. Fact-check: a second Claude pass trims every claim (background, stances, endorsements) that the
     field's own verified quotes do not support; a field left with nothing becomes "not_found".
Every new quote is checked verbatim against the extracted article text.

Run: uv run python -m demo.curate_candidates
"""

from __future__ import annotations

import re

import anthropic
from dotenv import find_dotenv, load_dotenv
from pydantic import BaseModel, Field
from tavily import TavilyClient

from pipeline.schema import Candidate, Citation, CitedText, candidate_path, load_election, save

EID = "2026-12-12-runoff"
MODEL = "claude-opus-5-5"
ENDORSEMENTS_URL = "https://www.statesman.com/news/article/austin-city-council-runoffs-endorsements-22527874.php"
ENDORSEMENTS_TITLE = "Statesman: Austin City Council runoff endorsements"


def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[*_`#>\[\]|]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in(quote: str, page: str) -> bool:
    q = _norm(quote)
    return len(q) >= 15 and q in page


class Quoted(BaseModel):
    text: str | None = Field(description="Plain statement, or null if the article doesn't say")
    quotes: list[str] = Field(description="Exact sentences copied verbatim from the ARTICLE")


class FromArticle(BaseModel):
    occupation: Quoted = Field(description="The candidate's job/role as the article describes it")
    endorsements: Quoted = Field(description="Who endorses this candidate per the article")


ARTICLE_SYSTEM = """You extract facts about ONE named candidate from ONE news article, strictly neutrally.
- Use only the ARTICLE. Copy quotes exactly, character for character, and make sure each quote is about
  THIS candidate (not their opponent).
- endorsements: list the organizations and people the article says endorse this candidate (including what
  "their website shows" and endorsements from eliminated candidates). EXCLUDE newspaper editorial-board
  endorsements and voter-guide picks. Write it as "Endorsed by X, Y and Z." with no adjectives.
- occupation: the candidate's job or role as the article describes it, e.g. "Business analyst and former
  state employee." If the article doesn't say, null."""

CHECK_SYSTEM = """You are a strict fact-checker. For each field you get a TEXT about a political candidate
and the QUOTES that are its only evidence. Return the text with every claim the quotes do not directly
support removed (positions, numbers, names, dates, roles must match the quotes; a quote that only asks a
question supports nothing). If the quotes show a mixed or conditional answer, say so plainly. Keep the
neutral wording and attribution ("She says…"); do not add anything. If nothing remains, return null."""


class CheckedField(BaseModel):
    name: str
    text: str | None


class Checked(BaseModel):
    fields: list[CheckedField]


def ask(client: anthropic.Anthropic, system: str, user: str, out: type[BaseModel], effort: str = "medium"):
    r = client.messages.parse(model=MODEL, max_tokens=16000, system=system, output_config={"effort": effort},
                              messages=[{"role": "user", "content": user}], output_format=out)
    if r.stop_reason == "refusal":
        raise RuntimeError(f"Claude declined: {r.stop_details}")
    return r.parsed_output


def cite(q: Quoted, page: str) -> CitedText:
    cites = [Citation(url=ENDORSEMENTS_URL, title=ENDORSEMENTS_TITLE, quote=x) for x in q.quotes if quote_in(x, page)]
    return CitedText(status="found", text=q.text, citations=cites) if q.text and cites else CitedText()


def fact_check(client: anthropic.Anthropic, c: Candidate) -> Candidate:
    fields = {"background": c.background, "endorsements": c.endorsements,
              **{f"stance:{s.issue}": s.position for s in c.stances}}
    found = {k: v for k, v in fields.items() if v.status == "found"}
    listing = "\n\n".join(f"## {k}\nTEXT: {v.text}\nQUOTES:\n" + "\n".join(f"- {x.quote}" for x in v.citations)
                          for k, v in found.items())
    res: Checked = ask(client, CHECK_SYSTEM, f"CANDIDATE: {c.name}\n\n{listing}\n\nReturn `fields`: one entry "
                       f"per field, with `name` exactly as given: {list(found)}", Checked, effort="low")
    out = {f.name: f.text for f in res.fields}
    if set(out) != set(found):  # safety: never wipe a record on a malformed reply
        raise RuntimeError(f"fact-check returned fields {sorted(out)}, expected {sorted(found)}")

    def upd(k: str, v: CitedText) -> CitedText:
        if k not in found:
            return v
        new = out[k]
        return CitedText(status="found", text=new, citations=v.citations) if new else CitedText()

    c.background = upd("background", c.background)
    c.endorsements = upd("endorsements", c.endorsements)
    for s in c.stances:
        s.position = upd(f"stance:{s.issue}", s.position)
    return c


def main() -> None:
    import sys
    dry = "--dry-run" in sys.argv
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), None)
    load_dotenv(find_dotenv())
    client, tv = anthropic.Anthropic(), TavilyClient()
    article = tv.extract(urls=[ENDORSEMENTS_URL])["results"][0]["raw_content"]
    page = _norm(article)
    print(f"article: {len(article):,} chars")

    election = load_election(EID)
    for race in election.races:
        for cid, name in zip(race.candidate_ids, race.candidate_names):
            if only and cid != only:
                continue
            path = candidate_path(EID, cid)
            c = Candidate.model_validate_json(path.read_text())
            got: FromArticle = ask(client, ARTICLE_SYSTEM, f"CANDIDATE: {name} ({race.office})\n\nARTICLE:\n{article}",
                                   FromArticle)
            c.endorsements = cite(got.endorsements, page)
            occ = cite(got.occupation, page)
            if occ.status == "found" and occ.text.rstrip(".").lower() not in (c.background.text or "").lower():
                c.background = CitedText(status="found",
                                         text=f"{occ.text.rstrip('.')}. {c.background.text or ''}".strip(),
                                         citations=occ.citations + c.background.citations)
            c = fact_check(client, c)
            c.sources_searched = sorted(set(c.sources_searched) | {ENDORSEMENTS_URL})
            if dry:
                print(c.model_dump_json(indent=1, include={"background", "endorsements", "stances"})[:6000])
            else:
                save(c, path)
            n = sum(s.position.status == "found" for s in c.stances)
            print(f"{race.id} {name:18} stances {n}/5 · background {c.background.status} · endorsements "
                  f"{c.endorsements.status} ({len(c.endorsements.citations)} quotes)")


if __name__ == "__main__":
    main()
