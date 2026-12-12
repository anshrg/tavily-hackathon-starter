"""Ask your ballot (owner: X). Live Claude + Tavily on top of the cached, cited records.

1. Ask: Claude answers a question using ONLY this election's cached records. Each record field is sent as a
   `search_result` block with citations on, so every sentence comes back tied to the record and quotes behind it.
2. What's new this week: a live Tavily search of Austin news sites (past 7 days), summarized by Claude with
   the same citation mechanism.
Every live answer is saved to cache/<election_id>/answers/; if a live call fails (or "Offline" is on), the saved
answer for the same question is shown instead.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import traceback
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import anthropic
import streamlit as st
from dotenv import find_dotenv, load_dotenv
from tavily import TavilyClient

from pipeline.propositions import NEWS_DOMAINS
from pipeline.schema import (
    CACHE_DIR, ISSUES, Candidate, CitedText, Election, Proposition, candidate_path, list_elections, now,
    proposition_path,
)

load_dotenv(find_dotenv())

MODEL = "claude-opus-5-5"  # same as pipeline/propositions.py
MODEL_LABEL = "Claude Opus 5.5"
PROP_FIELDS = {
    "plain_english": "In plain English", "yes_means": "A YES vote means", "no_means": "A NO vote means",
    "fiscal_impact": "Cost", "supporters": "Supporters", "opponents": "Opponents",
}
# Same rule as the proposition pipeline: newspaper editorial-board picks are left out (coverage is uneven).
EDITORIAL = re.compile(r"editorial|\bwe recommend\b|\brecommended (him|her|them)\b", re.I)

ASK_SYSTEM = """You answer Austin voters' questions about one ballot, using ONLY the search results provided.
Each search result is one cited fact from our records: a plain-English summary followed by the verbatim source
quotes it is based on.

Rules:
- Every factual sentence must be supported by the search results. Never use outside knowledge; never guess.
- If the records don't answer the question, say so in one sentence and suggest votetravis.gov. Topics listed
  under "No public source found" mean we searched and found nothing: say that, never fill the gap.
- Strictly neutral. No recommendations, rankings, scores, predictions, or judgments that one candidate or
  measure is better, stronger, more experienced or more popular. Never say who is likely to win.
- If the user asks who or what to vote for, or which option is better, politely decline in one or two sentences
  and point them to the side-by-side comparison on the "Your ballot" page. Do not hint at an answer.
- When a question covers several candidates, cover every one of them, in the order the records list them, with
  the same level of detail. Attribute positions to the candidate ("Alter says ..."). Don't comment on the order.
- Never mention newspaper editorial-board endorsements or recommendations, even if a record contains one.
- Never mention election results or vote counts.
- Plain English at about an 8th-grade level. Keep it short: at most about 120 words, as a few sentences or a
  short bullet list. No headings. Refer to the sources as "our records", not "search results"."""

NEWS_SYSTEM = """You summarize the past week's local news about one item on an Austin ballot for ordinary
voters, using ONLY the search results provided (articles a live web search just returned).

Rules:
- Report only what the articles say about the item named by the user. Ignore unrelated content.
- Every sentence must be supported by the search results. Never use outside knowledge.
- 2 to 5 short bullets. Start each with the outlet name, e.g. "KUT: ...".
- Strictly neutral: no recommendations, rankings, predictions or characterizations; skip polls, editorial-board
  endorsements and opinion pieces. Never report vote counts or election results.
- If none of the articles are about this item, reply exactly: "No new coverage of this in Austin local news in
  the past week." """


# ---------- data (read as UTF-8 so it also works on Windows) ----------

def _load(path: Path, model):
    return model.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else None


def load_election(eid: str) -> Election:
    return _load(CACHE_DIR / eid / "election.json", Election)


def md(text: str) -> str:
    """Streamlit renders $...$ as math; escape dollar amounts."""
    return text.replace("$", r"\$")


def plain(text: str, limit: int = 320) -> str:
    """Web-page snippet -> one plain line (drop markdown headings/bullets/links) for the sources list."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(^|\n)\s*(#+|[*+-]|\d+\.)\s+", " ", text)
    text = " ".join(text.replace("*", "").replace("|", " ").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


class Sources:
    """Records -> search_result blocks, plus what we need to map Claude's citations back to them."""

    def __init__(self) -> None:
        self.blocks: list[dict] = []
        self.meta: list[dict] = []  # parallel to blocks: label, and one URL per content block
        self.missing: list[str] = []

    def push(self, label: str, texts: list[str], urls: list[str], shown: list[str] | None = None) -> None:
        self.blocks.append({
            "type": "search_result", "source": urls[0], "title": label,
            "content": [{"type": "text", "text": t} for t in texts], "citations": {"enabled": True},
        })
        self.meta.append({"label": label, "urls": urls, "shown": shown or texts})

    def add(self, label: str, ct: CitedText, editorial_filter: bool = False) -> None:
        if ct.status != "found" or not ct.text or not ct.citations:
            self.missing.append(label)
            return
        summary, cites = ct.text, ct.citations
        if editorial_filter:
            summary = " ".join(s for s in re.split(r"(?<=[.!?])\s+", summary) if not EDITORIAL.search(s))
            cites = [c for c in cites if not EDITORIAL.search(c.quote)]
            if not summary.strip() or not cites:
                self.missing.append(label)
                return
        texts = [f"{label}: {summary}"] + [f'Quote from {domain(c.url)}: "{c.quote}"' for c in cites]
        shown = [summary] + [f"“{c.quote}”" for c in cites]
        self.push(label, texts, [cites[0].url] + [c.url for c in cites], shown)


def scopes(eid: str, election: Election) -> dict[str, str]:
    out = {"all": "The whole ballot"}
    for r in election.races:
        out[r.id] = r.office
    for pid in election.proposition_ids:
        p = _load(proposition_path(eid, pid), Proposition)
        out[pid] = p.title if p else pid
    return out


def build_sources(eid: str, election: Election, scope: str) -> Sources:
    src = Sources()
    for race in election.races:
        if scope not in ("all", race.id):
            continue
        for cid in race.candidate_ids:  # ballot order (alphabetical by last name)
            c = _load(candidate_path(eid, cid), Candidate)
            if not c:
                continue
            who = f"{c.name} ({race.office})"
            src.add(f"{who} · Background", c.background)
            for s in c.stances:
                src.add(f"{who} · {ISSUES[s.issue]}", s.position)
            src.add(f"{who} · Endorsements", c.endorsements, editorial_filter=True)
    for pid in election.proposition_ids:
        if scope not in ("all", pid):
            continue
        p = _load(proposition_path(eid, pid), Proposition)
        if not p:
            continue
        if not p.official_text.startswith("Official ballot wording not found"):
            src.push(f"{p.title} · Official ballot wording", [p.official_text], [election.official_url])
        for field, label in PROP_FIELDS.items():
            src.add(f"{p.title} · {label}", getattr(p, field))
    return src


def suggestions(election: Election, scope: str, label: str) -> list[str]:
    if scope.startswith("council-d"):
        d = scope.removeprefix("council-d")
        return [f"What do the District {d} candidates say about homelessness?",
                f"Who has endorsed the District {d} candidates?",
                f"Who should I vote for in District {d}?"]
    if scope.startswith("prop-"):
        short = label.split(":")[0]
        return [f"What does a YES vote on {short} do, and what would it cost me?",
                f"What happens if {short} fails?"]
    if election.races:
        return ["Which candidates talk about Project Connect or light rail?",
                "What do the candidates say about housing costs?",
                "Who should I vote for?"]
    return ["Which propositions would raise my property taxes?", "Which propositions change the City Charter?"]


# ---------- live calls ----------

@st.cache_resource
def claude() -> anthropic.Anthropic:
    return anthropic.Anthropic(timeout=45.0, max_retries=1)


@st.cache_resource
def tavily() -> TavilyClient:
    return TavilyClient()


def stream_claude(system: str, content: list[dict], placeholder) -> object:
    """Stream the answer into `placeholder`; return the final message (text blocks carry citations)."""
    text = ""
    with claude().beta.messages.stream(
        model=MODEL, max_tokens=16000, system=system,
        output_config={"effort": "low"},  # short grounded answers; keeps the live demo fast
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        messages=[{"role": "user", "content": content}],
    ) as stream:
        for event in stream:
            if event.type == "text":
                text += event.text
                placeholder.markdown(md(text) + " ▌")
        return stream.get_final_message()


def with_footnotes(final, meta: list[dict]) -> tuple[str, list[dict]]:
    """Claude's text with [n] markers after each cited span, and the list of sources behind them."""
    if final.stop_reason == "refusal":
        return "This question can't be answered here. The side-by-side view on **Your ballot** has every record.", []
    numbers: dict[int, int] = {}
    notes: list[dict] = []
    parts: list[str] = []
    for block in final.content:
        if block.type != "text":
            continue
        marks: list[int] = []
        for c in block.citations or []:
            if getattr(c, "type", "") != "search_result_location" or c.search_result_index >= len(meta):
                continue
            i = c.search_result_index
            if i not in numbers:
                numbers[i] = len(numbers) + 1
                span = slice(c.start_block_index, c.end_block_index)
                urls = meta[i]["urls"][span] or meta[i]["urls"][:1]
                quote = " … ".join(meta[i]["shown"][span]) or c.cited_text
                notes.append({"n": numbers[i], "label": meta[i]["label"], "quote": quote,
                              "urls": list(dict.fromkeys(urls))})
            if numbers[i] not in marks:
                marks.append(numbers[i])
        parts.append(md(block.text) + "".join(f" :blue-badge[{n}]" for n in marks))
    return "".join(parts).strip(), notes


def ask_live(eid: str, election: Election, scope: str, scope_label: str, question: str, status, placeholder) -> dict:
    src = build_sources(eid, election, scope)
    status.update(label=f"Live · {MODEL_LABEL} is reading {len(src.blocks)} cited records…")
    missing = ("\nNo public source found for: " + "; ".join(src.missing)) if src.missing else ""
    prompt = (f"Ballot: {election.name} ({election.date}). Question scope: {scope_label}.{missing}\n\n"
              f"Question: {question}")
    final = stream_claude(ASK_SYSTEM, src.blocks + [{"type": "text", "text": prompt}], placeholder)
    answer, notes = with_footnotes(final, src.meta)
    return {"answer": answer, "notes": notes, "how": f"{MODEL_LABEL} · {len(src.blocks)} cited records"}


def news_query(election: Election, scope: str, scope_label: str) -> str:
    race = next((r for r in election.races if r.id == scope), None)
    if race:
        return f"{race.office} runoff {' '.join(race.candidate_names)}"
    if scope.startswith("prop-"):
        return f"Austin {scope_label} {election.date[:4]}"
    return election.name


def news_live(eid: str, election: Election, scope: str, scope_label: str, question: str, status, placeholder) -> dict:
    query = news_query(election, scope, scope_label)
    status.update(label=f"Live · Tavily is searching {len(NEWS_DOMAINS)} Austin news sites (past 7 days)…")
    res = tavily().search(query=query, search_depth="advanced", max_results=6, chunks_per_source=3,
                          time_range="week", include_domains=NEWS_DOMAINS)
    results = [r for r in res.get("results", []) if r.get("content")]
    if not results:
        return {"answer": "No new coverage of this in Austin local news in the past week.", "notes": [],
                "how": f"Tavily search · 0 articles · “{query}”"}
    src = Sources()
    for r in results:
        chunks = [c.strip() for c in r["content"].split("[...]") if c.strip()]
        shown = [plain(c) for c in chunks]
        src.push(f"{domain(r['url'])}: {r.get('title', '')}", chunks, [r["url"]] * len(chunks), shown)
    status.update(label=f"Live · Tavily found {len(results)} articles · {MODEL_LABEL} is summarizing…")
    prompt = f"Item on the ballot: {scope_label} ({election.name}). Today is {date.today().isoformat()}."
    final = stream_claude(NEWS_SYSTEM, src.blocks + [{"type": "text", "text": prompt}], placeholder)
    answer, notes = with_footnotes(final, src.meta)
    return {"answer": answer, "notes": notes,
            "how": f"Tavily search ({len(results)} articles, past 7 days) + {MODEL_LABEL}"}


# ---------- saved answers (fallback when the network fails) ----------

def answer_path(eid: str, kind: str, scope: str, question: str) -> Path:
    key = hashlib.sha1(f"{kind}|{scope}|{' '.join(question.lower().split())}".encode()).hexdigest()[:12]
    return CACHE_DIR / eid / "answers" / f"{kind}-{key}.json"


def save_answer(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def load_answer(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------- rendering ----------

def show_answer(rec: dict, expanded: bool) -> None:
    st.markdown(rec["answer"])
    note = rec["how"] + (f" · {rec['seconds']:.1f} s" if rec.get("seconds") else "")
    if rec.get("saved_at"):
        note = f"Saved answer from {rec['saved_at'][:16].replace('T', ' ')} UTC · " + note
    st.caption(f":material/bolt: {note}")
    if rec["notes"]:
        with st.expander(f"Sources behind this answer ({len(rec['notes'])})", icon=":material/format_quote:",
                         expanded=expanded):
            for n in rec["notes"]:
                links = " · ".join(f"[{domain(u)}]({u})" for u in n["urls"])
                st.markdown(f":blue-badge[{n['n']}] **{md(n['label'])}**")
                st.caption(f"{md(n['quote'].strip())}  \n{links}")


def run(kind: str, eid: str, election: Election, scope: str, scope_label: str, question: str, offline: bool) -> None:
    path = answer_path(eid, kind, scope, question)
    with st.chat_message("assistant"):
        status = st.status("Live · starting…", expanded=False)
        placeholder = st.empty()
        rec = None
        if offline:
            saved = load_answer(path)
            status.update(label="Offline mode: saved answer" if saved else "Offline mode: no saved answer for this",
                          state="complete" if saved else "error")
            rec = saved and {**saved, "saved_at": saved["generated_at"]}
        else:
            started = time.time()
            try:
                live = ask_live if kind == "ask" else news_live
                rec = live(eid, election, scope, scope_label, question, status, placeholder)
                rec |= {"question": question, "scope": scope, "kind": kind, "seconds": time.time() - started,
                        "generated_at": now()}
                save_answer(path, rec)
                status.update(label=f"Live · answered in {rec['seconds']:.1f} s", state="complete")
            except Exception as exc:  # network, rate limit, bad key: fall back to the saved answer
                traceback.print_exc()  # full details in the terminal running streamlit
                error = f"{type(exc).__name__}: {str(exc)[:300]}"
                saved = load_answer(path)
                status.update(label=f"Live call failed ({type(exc).__name__})"
                                    + (": showing the saved answer" if saved else ""), state="error")
                status.code(error, language=None)
                rec = saved and {**saved, "saved_at": saved["generated_at"]}
        placeholder.empty()
        if rec:
            show_answer(rec, expanded=True)
            st.session_state.ask_history.append({"q": question, "rec": rec})
        elif not offline:
            st.warning("Couldn't reach Claude or Tavily, and there's no saved answer for this question yet. "
                       f"Error: `{error}`")


# ---------- page ----------

st.title("Ask your ballot")
st.markdown("Ask in your own words. Answers come **only** from our cited records, with the quote behind every "
            "sentence. No recommendations.")

elections = [e for e in list_elections() if e != "sample"] or list_elections()
default = next((i for i, e in enumerate(elections) if e >= date.today().isoformat()), 0)
names = {e: load_election(e).name for e in elections}
c1, c2, c3 = st.columns([3, 3, 1], vertical_alignment="bottom")
eid = c1.selectbox("Election", elections, index=default, format_func=names.get, key="ask_election")
election = load_election(eid)
options = scopes(eid, election)
scope = c2.selectbox("About", list(options), format_func=options.get, key=f"ask_scope_{eid}")
offline = c3.toggle("Offline", help="Show saved answers instead of calling Claude and Tavily live.")
scope_label = options[scope]

if "ask_history" not in st.session_state:
    st.session_state.ask_history = []

picked, kind = None, "ask"
st.caption("Try:")
cols = st.columns(4)
for col, q in zip(cols, suggestions(election, scope, scope_label)):
    if col.button(q, width="stretch"):
        picked = q
if cols[3].button("What's new this week?", icon=":material/travel_explore:", type="primary", width="stretch",
                  help="Live Tavily search of Austin news sites from the past 7 days, summarized by Claude."):
    picked, kind = f"What's new this week about {scope_label}?", "news"

typed = st.chat_input(f"Ask about {scope_label.lower() if scope == 'all' else scope_label}…")
question = typed or picked

for turn in st.session_state.ask_history:
    with st.chat_message("user"):
        st.markdown(md(turn["q"]))
    with st.chat_message("assistant"):
        show_answer(turn["rec"], expanded=False)

if question:
    with st.chat_message("user"):
        st.markdown(md(question))
    run(kind, eid, election, scope, scope_label, question, offline)

st.caption(":material/verified: Answers are generated live by Claude from the same cited records shown on "
           "**Your ballot**; \"What's new\" adds a live Tavily news search. Nothing here ranks or recommends. "
           "Always confirm with the official ballot at votetravis.gov.")
