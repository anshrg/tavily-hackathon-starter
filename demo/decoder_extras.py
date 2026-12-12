"""Decoder extras for propositions (owner: Z). Reads B's cached propositions; never edits them.

For each proposition this adds, in cache/<election_id>/extras/<prop_id>.json:
  * tweet       a one-line "if this ballot question were a tweet" headline. The joke is always about
                the *wording*, never the measure or its backers.
  * jargon      ballot-speak terms from the official wording, each with a plain meaning.
  * fine_print  deeper implications that aren't obvious from the wording (cited, quotes verified).
  * topics      which voter topics it touches (for the "personalize" toggle), each with a one-line why.
  * voices      what officials and groups said on the record, with a stance label (supports /
                opposes / mixed), each quote verified against the fetched page.
  * translations of all of the above plus B's plain-English fields (Spanish, Vietnamese, Chinese...).

Pipeline: Tavily search (official + local news, full page text) -> Claude structured output ->
code verifies every quote against the page text -> Claude translates the verified English.

Run:
    uv run python -m demo.decoder_extras                     # all props, Nov 3 2026 election
    uv run python -m demo.decoder_extras --only prop-b
    uv run python -m demo.decoder_extras --translate-only     # redo translations from cached English
"""

from __future__ import annotations

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Literal
from urllib.parse import urlparse

import anthropic
from dotenv import find_dotenv, load_dotenv
from pydantic import BaseModel, Field
from rich.console import Console
from tavily import TavilyClient

from pipeline.propositions import NEWS_DOMAINS, OFFICIAL_DOMAINS, _norm, ask, quote_in, search
from pipeline.schema import CACHE_DIR, Proposition, load_election, load_proposition, now

console = Console()
DEFAULT_EID = "2026-11-03-general"
MAX_PAGE_CHARS = 15_000

# Languages offered in the UI toggle. Codes are BCP-47; labels are each language's own name.
LANGUAGES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "zh": "中文",
    "ar": "العربية",
    "vi": "Tiếng Việt",
}

# Topics a voter can say they care about. The first five match pipeline.schema.ISSUES.
TOPICS: dict[str, str] = {
    "housing": "Housing & zoning",
    "homelessness": "Homelessness",
    "transit": "Transit & Project Connect",
    "public_safety": "Public safety & policing",
    "affordability": "Taxes, budget & affordability",
    "parks_libraries": "Parks, libraries & public spaces",
    "city_hall": "How City Hall works (elections, council, charter)",
}
TopicId = Literal["housing", "homelessness", "transit", "public_safety", "affordability",
                  "parks_libraries", "city_hall"]


# ---------- stored shapes ----------

class Voice(BaseModel):
    speaker: str
    role: str = Field("", description="e.g. 'Austin City Council Member, District 4' or 'advocacy group'")
    stance: Literal["supports", "opposes", "mixed"]
    summary: str = Field(description="One neutral sentence: what they said")
    quote: str
    url: str
    title: str = ""


class FinePrint(BaseModel):
    text: str
    quote: str
    url: str
    title: str = ""


class Jargon(BaseModel):
    term: str
    meaning: str


class TopicNote(BaseModel):
    topic: TopicId
    why: str = Field(description="One neutral sentence on how this measure touches the topic")


class Headline(BaseModel):
    headline: str = Field(description="The article title exactly as the outlet published it")
    domain: str
    url: str
    published: str | None = None
    tone: Literal["favorable", "critical", "neutral"] = Field(
        description="How the headline and snippet frame the measure (Claude's read), not the outlet's politics")
    tone_reason: str = ""


class Localized(BaseModel):
    """All user-facing text for one language. Lists line up 1:1 with the English lists."""
    tweet: str
    plain_english: str | None = None
    yes_means: str | None = None
    no_means: str | None = None
    fiscal_impact: str | None = None
    jargon_meanings: list[str] = []
    fine_print: list[str] = []
    topic_whys: list[str] = []
    voice_summaries: list[str] = []
    official_text: str | None = None


class Extras(BaseModel):
    prop_id: str
    election_id: str
    tweet: str
    jargon: list[Jargon] = []
    fine_print: list[FinePrint] = []
    topics: list[TopicNote] = []
    voices: list[Voice] = []
    headlines: list[Headline] = []
    translations: dict[str, Localized] = {}
    sources_searched: list[str] = []
    generated_at: str = ""


def extras_path(eid: str, pid: str):
    return CACHE_DIR / eid / "extras" / f"{pid}.json"


def load_extras(eid: str, pid: str) -> Extras | None:
    p = extras_path(eid, pid)
    return Extras.model_validate_json(p.read_text()) if p.exists() else None


# ---------- Claude output shapes ----------

class QuotedItem(BaseModel):
    text: str
    source_index: int
    quote: str = Field(description="Exact sentence copied verbatim from that source")


class VoiceDraft(BaseModel):
    speaker: str
    role: str
    stance: Literal["supports", "opposes", "mixed"]
    summary: str
    source_index: int
    quote: str = Field(description="Exact words copied verbatim from that source, ideally the speaker's own")


class ExtrasDraft(BaseModel):
    tweet: str
    jargon: list[Jargon]
    fine_print: list[QuotedItem]
    topics: list[TopicNote]
    voices: list[VoiceDraft]


SYSTEM = """You help ordinary Austin voters understand ballot propositions. You are strictly neutral.

You get a VERIFIED RECORD (already fact-checked) and numbered SOURCES. Produce:

1. tweet: one line, at most 230 characters, that a regular person would actually read: the
   proposition in plain words, with light humor about how dense or odd the official ballot WORDING
   is. The joke is only ever about the wording or bureaucratese, never about the measure, its
   supporters, its opponents, or anyone who votes either way. State facts only from the VERIFIED
   RECORD. Never hint at which vote is better. Never mention results. At most one emoji. No hashtags.
2. jargon: 2-5 terms or phrases copied from the OFFICIAL WORDING that a regular voter might not
   understand (e.g. "general obligation bonds"), each with a short everyday meaning (under 20 words).
3. fine_print: 0-3 deeper implications that are NOT obvious from the ballot wording (what actually
   changes, who decides afterwards, what it costs over time, what it does not do). Each must be
   stated by a SOURCE and backed by a quote copied EXACTLY from it. Neutral, factual, under 35 words.
4. topics: which voter topics this measure clearly touches (usually 1-2), each with one neutral
   sentence on how. Only pick a topic if the connection is direct.
5. voices: up to 6 public officials, candidates, organizations or campaigns that the SOURCES show
   taking a position on THIS proposition. stance is "supports", "opposes" or "mixed". The quote must
   be copied EXACTLY from the source (ideally their own words, otherwise the sentence reporting their
   position). "supports"/"opposes" only for a public position FOR or AGAINST the measure itself. A
   council vote to place (or not place) it on the ballot, a staff recommendation, or a suggestion to
   delay is NOT a position on the measure: if the person also publicly voiced both praise and doubts
   about the measure itself, use "mixed"; otherwise leave them out. Never a newspaper editorial board
   or a voter-guide pick. Include every side the sources show; do not pad one side. If none, return [].

Use only the VERIFIED RECORD and SOURCES. Never use outside knowledge. Never mention election
results, vote counts, or whether it passed. Never recommend a vote."""


TRANSLATE_SYSTEM = """You translate voter information for Austin, Texas, for native speakers. Keep the
meaning exact and neutral, keep every number, dollar amount, name and date. Write at about an 8th-grade
reading level, the way a good county voter guide would. Translate proper names of organizations only
if they have a well-known official translation; keep people's names as they are. Keep "YES"/"NO" as the
natural words for a ballot vote in that language. Return null for any field given as null. Lists must
have the same length and order as the English lists."""


LANG_NAMES = {"es": "Spanish", "zh": "Simplified Chinese", "ar": "Modern Standard Arabic", "vi": "Vietnamese"}


# ---------- pipeline ----------

def gather(tv: TavilyClient, eid: str, p: Proposition) -> list[dict]:
    year = eid[:4]
    letter_title = p.title.replace(":", "")
    queries = [
        (f"Austin {year} {letter_title} council member mayor said support oppose", NEWS_DOMAINS, 6),
        (f"Austin {year} {letter_title} campaign endorse PAC statement", NEWS_DOMAINS + OFFICIAL_DOMAINS, 4),
    ]
    seen, out = set(), []
    with ThreadPoolExecutor(2) as ex:
        for results in ex.map(lambda q: search(tv, *q), queries):
            for r in results:
                if r["url"] not in seen:
                    seen.add(r["url"])
                    out.append(r)
    # B's own cited pages too, so fine print can lean on the official election order.
    return out


def record_text(p: Proposition) -> str:
    rows = [f"TITLE: {p.title}", f"OFFICIAL WORDING: {p.official_text}"]
    for f in ["plain_english", "yes_means", "no_means", "fiscal_impact", "supporters", "opponents"]:
        ct = getattr(p, f)
        rows.append(f"{f.upper()}: {ct.text or '(not found)'}")
    return "\n".join(rows)


def build(tv: TavilyClient, client: anthropic.Anthropic, eid: str, p: Proposition) -> Extras:
    sources = gather(tv, eid, p)
    pages = [(r.get("raw_content") or r["content"])[:MAX_PAGE_CHARS] for r in sources]
    normed = [_norm(t) for t in pages]
    srcs = "\n\n".join(f"[{i}] {r['url']} — {r.get('title', '')}\n{pages[i]}" for i, r in enumerate(sources))
    d: ExtrasDraft = ask(client, f"VERIFIED RECORD:\n{record_text(p)}\n\nSOURCES:\n{srcs}\n\n"
                                 f"Write the extras for {p.title} only. Ignore other propositions in the sources.",
                         ExtrasDraft, system=SYSTEM)

    def ok(i: int, q: str) -> bool:
        return 0 <= i < len(sources) and quote_in(q, normed[i])

    fine = [FinePrint(text=f.text, quote=f.quote, url=sources[f.source_index]["url"],
                      title=sources[f.source_index].get("title", ""))
            for f in d.fine_print if ok(f.source_index, f.quote)]
    voices = [Voice(speaker=v.speaker, role=v.role, stance=v.stance, summary=v.summary, quote=v.quote,
                    url=sources[v.source_index]["url"], title=sources[v.source_index].get("title", ""))
              for v in d.voices if ok(v.source_index, v.quote)]
    official = _norm(p.official_text)
    jargon = [j for j in d.jargon if _norm(j.term) in official]
    dropped = (len(d.fine_print) - len(fine)) + (len(d.voices) - len(voices)) + (len(d.jargon) - len(jargon))
    console.print(f"  {p.id}: {len(voices)} voices, {len(fine)} fine print, {len(jargon)} jargon"
                  f"  [dim]({dropped} unverifiable items dropped, {len(sources)} sources)[/dim]")
    return Extras(prop_id=p.id, election_id=eid, tweet=d.tweet, jargon=jargon, fine_print=fine,
                  topics=d.topics, voices=voices, sources_searched=[s["url"] for s in sources],
                  generated_at=now())


def translate(client: anthropic.Anthropic, p: Proposition, x: Extras) -> Extras:
    english = Localized(
        tweet=x.tweet, plain_english=p.plain_english.text, yes_means=p.yes_means.text,
        no_means=p.no_means.text, fiscal_impact=p.fiscal_impact.text,
        jargon_meanings=[j.meaning for j in x.jargon], fine_print=[f.text for f in x.fine_print],
        topic_whys=[t.why for t in x.topics], voice_summaries=[v.summary for v in x.voices],
        official_text=p.official_text,
    )
    todo = [c for c in LANG_NAMES if c not in x.translations or x.translations["en"] != english]

    def one(code: str) -> Localized:
        return ask(client, f"Translate every field of this JSON into {LANG_NAMES[code]}:\n\n"
                           + english.model_dump_json(indent=1), Localized, system=TRANSLATE_SYSTEM, effort="low")

    with ThreadPoolExecutor(len(todo) or 1) as ex:
        done = dict(zip(todo, ex.map(one, todo)))
    x.translations = {"en": english, **{c: x.translations[c] for c in LANG_NAMES if c in x.translations}, **done}
    return x


HEADLINE_DOMAINS = NEWS_DOMAINS + ["kxan.com", "kvue.com", "fox7austin.com", "axios.com", "houstonchronicle.com"]
NON_NEWS = {"ballotpedia.org", "vote411.org"}
BALLOT_WORDS = re.compile(r"\b(prop|props|proposition|propositions|ballot|bonds?|charter|election|vote|voters?|"
                          r"amendments?|measures?|audits?|petition)\b", re.I)
RESULTS_WORDS = re.compile(r"\b(pass|passed|passes|fail|failed|fails|results?|rejects?|rejected|wins?|won)\b|\?$",
                           re.I)


class ToneRow(BaseModel):
    index: int
    about_this_measure: bool = Field(description="True if the article covers THIS proposition: about it, about "
                                                 "the package it is part of, or a ballot guide that explains it")
    reports_results: bool = Field(description="True if the headline or snippet reports how the vote turned out")
    tone: Literal["favorable", "critical", "neutral"]
    reason: str = Field(description="Under 15 words, pointing at the wording that sets the tone")


class ToneList(BaseModel):
    rows: list[ToneRow]


TONE_SYSTEM = """You label how news headlines FRAME a ballot measure, for a neutral voter guide.
For each numbered article (headline + snippet): is it mainly about the given proposition? Then tone:
"favorable" if the framing leans toward the measure's benefits or backers, "critical" if it leans toward
costs, risks or opponents, "neutral" if it is straight explanation or both sides. Judge only the wording
shown, not the outlet. Most explainer headlines are neutral; do not force a lean."""


def headlines(tv: TavilyClient, client: anthropic.Anthropic, eid: str, p: Proposition) -> list[Headline]:
    q = f"Austin {eid[:4]} {p.title.replace(':', '')}"
    domains = [d for d in HEADLINE_DOMAINS if d not in NON_NEWS]
    # topic="news" only reaches back a few weeks, so the general index finds the pre-election coverage.
    r = tv.search(query=q + " news", search_depth="advanced", max_results=12, include_domains=domains)
    seen_titles, results = set(), []
    for x in r.get("results", []):
        key = (x.get("title") or "").strip().lower()
        if key and key not in seen_titles and not x["url"].endswith(".pdf"):
            seen_titles.add(key)
            results.append(x)
    if not results:
        return []
    listing = "\n\n".join(f"[{i}] {x['title']}\n{(x.get('content') or '')[:600]}" for i, x in enumerate(results))
    rows: ToneList = ask(client, f"PROPOSITION: {p.title}\nOFFICIAL WORDING: {p.official_text}\n\nARTICLES:\n{listing}",
                         ToneList, system=TONE_SYSTEM, effort="low")
    out, seen = [], set()
    for row in rows.rows:
        ok = row.about_this_measure and not row.reports_results
        if ok and 0 <= row.index < len(results) and row.index not in seen:
            seen.add(row.index)
            x = results[row.index]
            m = re.search(r"/(20\d\d)[/-](\d\d)[/-](\d\d)", x["url"])
            published = x.get("published_date") or ("-".join(m.groups()) if m else None)
            title = re.split(r"\s[|•–-]\s(?=[^|•–-]*$)", x["title"])[0].strip()  # drop " | KUT Radio..." tails
            if (len(title.split()) < 5 or "NPR Station" in title or RESULTS_WORDS.search(title)
                    or not BALLOT_WORDS.search(title)):
                continue  # outlet name instead of a headline, or a results story (we never show results)
            out.append(Headline(headline=title, domain=urlparse(x["url"]).netloc.removeprefix("www."),
                                url=x["url"], published=published, tone=row.tone, tone_reason=row.reason))
    return out[:6]


def run_one(tv, client, eid: str, pid: str, translate_only: bool, headlines_only: bool = False) -> str:
    p = load_proposition(eid, pid)
    if not p:
        return f"{pid}: no proposition record"
    x = load_extras(eid, pid) if (translate_only or headlines_only) else None
    if headlines_only:
        if x is None:
            return f"{pid}: no extras yet; run without --headlines-only first"
        x.headlines = headlines(tv, client, eid, p)
        extras_path(eid, pid).write_text(x.model_dump_json(indent=2) + "\n")
        return f"{pid}: ✓ {len(x.headlines)} headlines"
    if x is None:
        x = build(tv, client, eid, p)
        x.headlines = headlines(tv, client, eid, p)
    x = translate(client, p, x)
    path = extras_path(eid, pid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(x.model_dump_json(indent=2) + "\n")
    return f"{pid}: ✓ {path.relative_to(CACHE_DIR.parent)}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--election-id", default=DEFAULT_EID)
    ap.add_argument("--only", help="Only this proposition id, e.g. prop-b")
    ap.add_argument("--translate-only", action="store_true")
    ap.add_argument("--headlines-only", action="store_true", help="Only (re)fetch news headlines + tone")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()
    load_dotenv(find_dotenv())
    tv, client = TavilyClient(), anthropic.Anthropic()
    pids = [args.only] if args.only else load_election(args.election_id).proposition_ids
    console.print(f"[bold]Decoder extras[/] for {len(pids)} propositions · {args.election_id}")
    with ThreadPoolExecutor(args.workers) as ex:
        futs = [ex.submit(run_one, tv, client, args.election_id, pid, args.translate_only, args.headlines_only)
                for pid in pids]
        for f in futs:
            try:
                console.print(f.result())
            except Exception as e:  # keep going; one bad prop shouldn't sink the batch
                console.print(f"[red]failed:[/] {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
