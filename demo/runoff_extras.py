"""Decoder extras for today's runoff races (owner: Z). Reads A's candidate records; never edits them.

Per race, in cache/<election_id>/extras/race-<race_id>.json:
  * voices     who publicly backs or criticizes which candidate, on the record, quote verified
  * headlines  local news about the race, with a framing label and the outlet's rating (UI side)
  * translations of both candidates' cited background, five issue positions and endorsements,
    plus the voice summaries, into Spanish, Chinese, Arabic and Vietnamese.

Same treatment for both candidates in a race: the same search templates, the same rules.
No joke headlines for candidates (neutrality).

Run:
    uv run python -m demo.runoff_extras                 # all races
    uv run python -m demo.runoff_extras --only council-d5
"""

from __future__ import annotations

import argparse
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from urllib.parse import urlparse

import anthropic
from dotenv import find_dotenv, load_dotenv
from pydantic import BaseModel, Field
from rich.console import Console
from tavily import TavilyClient

from demo.decoder_extras import LANG_NAMES, RESULTS_WORDS, TRANSLATE_SYSTEM
from pipeline.propositions import NEWS_DOMAINS, _norm, ask, quote_in, search
from pipeline.schema import CACHE_DIR, ISSUES, Candidate, load_candidate, load_election, now

console = Console()
DEFAULT_EID = "2026-12-12-runoff"
MAX_PAGE_CHARS = 15_000
RACE_NEWS = [d for d in NEWS_DOMAINS if d not in {"ballotpedia.org", "vote411.org"}] + [
    "kxan.com", "kvue.com", "fox7austin.com", "axios.com"]


# ---------- stored shapes ----------

class RaceVoice(BaseModel):
    speaker: str
    role: str = ""
    candidate: str = Field(description="The candidate this statement is about, exactly as named on the ballot")
    stance: Literal["supports", "opposes", "mixed"]
    summary: str
    quote: str
    url: str
    title: str = ""


class RaceHeadline(BaseModel):
    headline: str
    domain: str
    url: str
    published: str | None = None
    tone: Literal["favorable", "critical", "neutral"]
    subject: str | None = Field(None, description="Candidate the framing leans about, if not neutral")
    tone_reason: str = ""


class CandLocalized(BaseModel):
    id: str
    background: str | None = None
    housing: str | None = None
    homelessness: str | None = None
    transit: str | None = None
    public_safety: str | None = None
    affordability: str | None = None
    endorsements: str | None = None


class RaceLocalized(BaseModel):
    office: str
    candidates: list[CandLocalized]
    voice_summaries: list[str] = []


class RaceExtras(BaseModel):
    race_id: str
    election_id: str
    voices: list[RaceVoice] = []
    headlines: list[RaceHeadline] = []
    translations: dict[str, RaceLocalized] = {}
    sources_searched: list[str] = []
    generated_at: str = ""


def race_extras_path(eid: str, race_id: str):
    return CACHE_DIR / eid / "extras" / f"race-{race_id}.json"


def load_race_extras(eid: str, race_id: str) -> RaceExtras | None:
    p = race_extras_path(eid, race_id)
    return RaceExtras.model_validate_json(p.read_text()) if p.exists() else None


# ---------- Claude shapes ----------

class VoiceDraft(BaseModel):
    speaker: str
    role: str
    candidate: str
    stance: Literal["supports", "opposes", "mixed"]
    summary: str
    source_index: int
    quote: str


class VoiceList(BaseModel):
    voices: list[VoiceDraft]


VOICES_SYSTEM = """You help ordinary Austin voters see who is saying what about a city council runoff.
Strictly neutral. From the numbered SOURCES only, list up to 4 public figures or organizations per
candidate (elected officials, unions, advocacy groups, party organizations, former opponents) that
publicly back ("supports") or criticize ("opposes") a candidate in THIS race, or voice both
("mixed"). The quote must be copied EXACTLY from the source: the person's own words, or the sentence
reporting the endorsement. Apply the same standard to both candidates; never pad one side. Do not
include newspaper editorial boards or voter-guide picks. Do not include the candidates' statements
about themselves. summary: one neutral sentence. Never mention results; never recommend anyone."""


class ToneRow(BaseModel):
    index: int
    about_this_race: bool
    reports_results: bool
    tone: Literal["favorable", "critical", "neutral"]
    subject: str | None = Field(description="If favorable/critical: which candidate, exactly as named")
    reason: str = Field(description="Under 15 words, pointing at the wording")


class ToneList(BaseModel):
    rows: list[ToneRow]


TONE_SYSTEM = """You label how news headlines FRAME a city council runoff, for a neutral voter guide.
For each numbered article (headline + snippet): is it about this race (or a runoff guide covering it)?
Does it report the outcome of the vote? Tone: "neutral" for straight coverage or both sides (most
coverage); "favorable" or "critical" only if the wording clearly leans toward or against one candidate,
and then name that candidate in subject. Judge only the wording shown, not the outlet."""


# ---------- pipeline ----------

def district(race_id: str) -> str:
    return race_id.removeprefix("council-d")


def gather(tv: TavilyClient, race_id: str, names: list[str]) -> list[dict]:
    d = district(race_id)
    queries = [(f"Austin City Council District {d} runoff 2026 {names[0]} {names[1]}", RACE_NEWS, 6)]
    queries += [(f"{n} Austin City Council District {d} runoff endorsed by", RACE_NEWS, 4) for n in names]
    seen, out = set(), []
    with ThreadPoolExecutor(len(queries)) as ex:
        for results in ex.map(lambda q: search(tv, *q), queries):
            for r in results:
                if r["url"] not in seen:
                    seen.add(r["url"])
                    out.append(r)
    return out


def voices(client, office: str, names: list[str], sources: list[dict]) -> list[RaceVoice]:
    pages = [(r.get("raw_content") or r["content"])[:MAX_PAGE_CHARS] for r in sources]
    normed = [_norm(p) for p in pages]
    srcs = "\n\n".join(f"[{i}] {r['url']} — {r.get('title', '')}\n{pages[i]}" for i, r in enumerate(sources))
    d: VoiceList = ask(client, f"RACE: {office}\nCANDIDATES: {', '.join(names)}\n\nSOURCES:\n{srcs}",
                       VoiceList, system=VOICES_SYSTEM)
    out = []
    for v in d.voices:
        if v.candidate in names and 0 <= v.source_index < len(sources) and quote_in(v.quote, normed[v.source_index]):
            s = sources[v.source_index]
            out.append(RaceVoice(**v.model_dump(exclude={"source_index"}), url=s["url"], title=s.get("title", "")))
    return out


def headlines(tv, client, race_id: str, office: str, names: list[str]) -> list[RaceHeadline]:
    d = district(race_id)
    r = tv.search(query=f"Austin District {d} council runoff {names[0]} {names[1]} news",
                  search_depth="advanced", max_results=12, include_domains=RACE_NEWS)
    last = [n.split()[-1].lower() for n in names]
    seen, results = set(), []
    for x in r.get("results", []):
        title = re.split(r"\s[|•–-]\s(?=[^|•–-]*$)", (x.get("title") or ""))[0].strip()
        relevant = re.search(rf"\b(district {d}|runoff|{'|'.join(map(re.escape, last))})\b", title, re.I)
        if (title.lower() not in seen and relevant and len(title.split()) >= 5 and not x["url"].endswith(".pdf")
                and not RESULTS_WORDS.search(title)):
            seen.add(title.lower())
            results.append((title, x))
    if not results:
        return []
    listing = "\n\n".join(f"[{i}] {t}\n{(x.get('content') or '')[:600]}" for i, (t, x) in enumerate(results))
    rows: ToneList = ask(client, f"RACE: {office}\nCANDIDATES: {', '.join(names)}\n\nARTICLES:\n{listing}",
                         ToneList, system=TONE_SYSTEM, effort="low")
    out, used = [], set()
    for row in rows.rows:
        if row.about_this_race and not row.reports_results and 0 <= row.index < len(results) and row.index not in used:
            used.add(row.index)
            title, x = results[row.index]
            m = re.search(r"/(20\d\d)[/-](\d\d)[/-](\d\d)", x["url"])
            tone = row.tone if row.subject in names else "neutral"
            out.append(RaceHeadline(headline=title, domain=urlparse(x["url"]).netloc.removeprefix("www."), url=x["url"],
                                    published=x.get("published_date") or ("-".join(m.groups()) if m else None),
                                    tone=tone, subject=row.subject if tone != "neutral" else None,
                                    tone_reason=row.reason))
    return out[:6]


def english(office: str, cands: list[Candidate], vs: list[RaceVoice]) -> RaceLocalized:
    def cl(c: Candidate) -> CandLocalized:
        pos = {s.issue: s.position.text for s in c.stances}
        return CandLocalized(id=c.id, background=c.background.text, endorsements=c.endorsements.text,
                             **{k: pos.get(k) for k in ISSUES})
    return RaceLocalized(office=office, candidates=[cl(c) for c in cands], voice_summaries=[v.summary for v in vs])


def translate(client, en: RaceLocalized) -> dict[str, RaceLocalized]:
    def one(code: str) -> RaceLocalized:
        return ask(client, f"Translate every text field of this JSON into {LANG_NAMES[code]}. Keep every \"id\" "
                           "value unchanged:\n\n" + en.model_dump_json(indent=1),
                   RaceLocalized, system=TRANSLATE_SYSTEM, effort="low")
    with ThreadPoolExecutor(2) as ex:  # stay under the org's concurrent-request limit
        return {"en": en, **dict(zip(LANG_NAMES, ex.map(one, LANG_NAMES)))}


def run_race(tv, client, eid: str, race) -> str:
    cands = [c for cid in race.candidate_ids if (c := load_candidate(eid, cid))]
    names = [c.name for c in cands]
    sources = gather(tv, race.id, names)
    vs = voices(client, race.office, names, sources)
    hs = headlines(tv, client, race.id, race.office, names)
    x = RaceExtras(race_id=race.id, election_id=eid, voices=vs, headlines=hs,
                   translations=translate(client, english(race.office, cands, vs)),
                   sources_searched=[s["url"] for s in sources], generated_at=now())
    path = race_extras_path(eid, race.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(x.model_dump_json(indent=2) + "\n")
    per = {n: sum(v.candidate == n for v in vs) for n in names}
    return f"{race.id}: ✓ voices {per} · {len(hs)} headlines · {len(sources)} sources"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--election-id", default=DEFAULT_EID)
    ap.add_argument("--only", help="e.g. council-d5")
    args = ap.parse_args()
    load_dotenv(find_dotenv())
    tv, client = TavilyClient(), anthropic.Anthropic()
    races = [r for r in load_election(args.election_id).races if not args.only or r.id == args.only]
    console.print(f"[bold]Runoff extras[/] for {len(races)} races · {args.election_id}")
    with ThreadPoolExecutor(2) as ex:
        for res in ex.map(lambda r: _safe(tv, client, args.election_id, r), races):
            console.print(res)


def _safe(tv, client, eid, race) -> str:
    try:
        return run_race(tv, client, eid, race)
    except Exception as e:
        return f"[red]{race.id} failed:[/] {type(e).__name__}: {e}"


if __name__ == "__main__":
    main()
