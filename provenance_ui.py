"""Show how each record was built: Tavily calls, sources read, quotes verified (shared UI helpers).

Reads the provenance sidecars the proposition pipeline writes (cache/<eid>/provenance/<pid>.json)
and the candidates' `sources_searched`. Used by app_pages/ballot.py and app_pages/how.py.
"""

from __future__ import annotations

import json
from functools import lru_cache
from urllib.parse import urlparse

import streamlit as st

from pipeline.schema import CACHE_DIR, CitedText, list_elections, load_candidate, load_election

# Domains the pipelines search (pipeline/propositions.py and pipeline/candidates.py), labelled by type.
OFFICIAL = ["austintexas.gov", "votetravis.gov", "traviscountytx.gov", "sos.state.tx.us", "votetexas.gov"]
NEWS = ["kut.org", "statesman.com", "communityimpact.com", "austinmonitor.com", "thedailytexan.com",
        "austin.culturemap.com", "texastribune.org", "austinchronicle.com", "ballotpedia.org", "vote411.org",
        "kxan.com", "kvue.com", "cbsaustin.com", "fox7austin.com", "axios.com"]

FIELD_LABELS = {"plain_english": "Plain English", "yes_means": "A YES vote", "no_means": "A NO vote",
                "fiscal_impact": "Cost", "supporters": "Supporters", "opponents": "Opponents"}


def md(text: str) -> str:
    """Escape '$' so Streamlit doesn't read dollar amounts as LaTeX math."""
    return text.replace("$", "\\$")


def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def source_kind(url: str) -> str:
    host = domain(url)
    if any(host == d or host.endswith("." + d) for d in OFFICIAL):
        return "official"
    if any(host == d or host.endswith("." + d) for d in NEWS):
        return "news"
    return "web"


def kind_badge(url: str) -> str:
    return {"official": ":blue-badge[:material/account_balance: Official]",
            "news": ":gray-badge[:material/newspaper: Local news]",
            "web": ":gray-badge[:material/language: Web]"}[source_kind(url)]


# ---------- loading ----------

def load_provenance(election_id: str, prop_id: str) -> dict | None:
    p = CACHE_DIR / election_id / "provenance" / f"{prop_id}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _cited_fields(c) -> list[CitedText]:
    return [c.background, c.endorsements, *(s.position for s in c.stances)]


@lru_cache(maxsize=1)
def _stats_cached(stamp: tuple) -> dict:
    props, cands = [], []
    for eid in list_elections():
        if eid == "sample":
            continue
        e = load_election(eid)
        for pid in e.proposition_ids:
            pv = load_provenance(eid, pid)
            if not pv:
                continue
            calls = pv.get("tavily_calls", [])
            s = pv["summary"]
            props.append({
                "Election": e.name.split(",")[0], "Proposition": "Prop " + pid.removeprefix("prop-").upper(),
                "Tavily searches": sum(c["tool"] == "tavily.search" for c in calls),
                "Tavily extracts": sum(len(c.get("ok", [])) for c in calls if c["tool"] == "tavily.extract"),
                "Pages read": s["sources_read"],
                "Quotes proposed": s["quotes_proposed"], "Quotes verified": s["quotes_verified"],
                "Quotes dropped": s["quotes_dropped"],
                "Fact-check edits": s["claims_trimmed_by_fact_check"] + s["fields_removed_by_fact_check"],
                "Fields cited": f"{s['fields_found']}/{s['fields_total']}",
                "_urls": [x["url"] for x in pv.get("sources", [])],
            })
        for race in e.races:
            for cid in race.candidate_ids:
                c = load_candidate(eid, cid)
                if not c:
                    continue
                cites = [ct for f in _cited_fields(c) for ct in f.citations]
                props_found = sum(f.status == "found" for f in _cited_fields(c))
                cands.append({
                    "Race": race.office.replace("Austin City Council, ", ""), "Candidate": c.name,
                    "Tavily searches": sum(not s.startswith("http") for s in c.sources_searched),
                    "Tavily extracts": sum(s.startswith("http") for s in c.sources_searched),
                    "Quotes verified": len(cites),
                    "Fields cited": f"{props_found}/{len(_cited_fields(c))}",
                    "_urls": [x.url for x in cites],
                })
    return {"props": props, "cands": cands}


def pipeline_stats() -> dict:
    """Per-record pipeline numbers for every election in cache/ (recomputed when files change)."""
    files = sorted(CACHE_DIR.glob("*/provenance/*.json")) + sorted(CACHE_DIR.glob("*/candidates/*.json"))
    return _stats_cached(tuple((str(f), f.stat().st_mtime) for f in files))


# ---------- rendering ----------

def render_provenance(prov: dict) -> None:
    """The 'How we decoded this' panel for one proposition."""
    s = prov["summary"]
    calls = prov.get("tavily_calls", [])
    n_search = sum(c["tool"] == "tavily.search" for c in calls)
    n_extract = sum(len(c.get("ok", [])) for c in calls if c["tool"] == "tavily.extract")
    m = st.columns(5)
    m[0].metric("Tavily searches", n_search, border=True)
    m[1].metric("Tavily extracts", n_extract, border=True)
    m[2].metric("Pages Claude read", s["sources_read"], border=True)
    m[3].metric("Quotes verified", f"{s['quotes_verified']} / {s['quotes_proposed']}", border=True)
    m[4].metric("Quotes dropped", s["quotes_dropped"], border=True,
                help="Quotes Claude proposed that our code could not find, word for word, on the fetched page.")

    st.markdown("##### :material/travel_explore: 1 · Tavily finds and reads the sources")
    for c in calls:
        if c["tool"] == "tavily.search":
            where = {"official": "official City & County sites", "news": "local news sites"}.get(c["domains"], c["domains"])
            st.markdown(f"- `search` on **{where}**: _{md(c['query'])}_ → {len(c['results'])} pages")
        else:
            st.markdown(f"- `extract` from **{len(c.get('ok', []))} official documents**, keeping the passages "
                        f"about: _{md(c['query'])}_")
    for x in prov.get("sources", []):
        via = ":violet-badge[extract]" if x["via"] == "tavily.extract" else ":gray-badge[search]"
        st.markdown(f"{kind_badge(x['url'])} {via} [{md(x['title'] or domain(x['url']))}]({x['url']}) "
                    f":gray[· {x['chars_read']:,} chars]")

    st.markdown(f"##### :material/auto_awesome: 2 · Claude ({prov.get('model', 'Claude')}) explains, quoting only those pages")
    st.markdown("##### :material/fact_check: 3 · Our code checks every quote against the page it came from")
    ot = prov.get("official_text", {})
    if ot.get("verified_verbatim"):
        st.markdown(f":green[:material/check_circle:] Official ballot wording matched word for word in "
                    f"[{domain(ot['source_url'])}]({ot['source_url']}).")
    for name, f in prov.get("fields", {}).items():
        label = FIELD_LABELS.get(name, name)
        qs = f["quotes"]
        if not qs:
            st.markdown(f"**{label}**: :gray[no source said this → shown as \"not found\"]")
            continue
        ok = sum(q["verified"] for q in qs)
        st.markdown(f"**{label}**: {ok}/{len(qs)} quotes verified")
        for q in qs:
            if not q["verified"]:
                st.markdown(f"&nbsp;&nbsp;:red[:material/cancel: dropped, not on the page:] ~~{md(q['quote'])}~~")

    edits = {n: f for n, f in prov.get("fields", {}).items() if f.get("fact_check") in ("trimmed", "removed")}
    st.markdown("##### :material/rule: 4 · A second Claude pass removes anything the quotes don't back up")
    if not edits:
        st.caption("No changes needed.")
    for name, f in edits.items():
        with st.container(border=True):
            st.markdown(f"**{FIELD_LABELS.get(name, name)}** · {'removed' if f['fact_check'] == 'removed' else 'trimmed'}")
            a, b = st.columns(2)
            a.caption("Claude's first draft")
            a.markdown(f":gray[{md(f['claude_draft'] or '')}]")
            b.caption("After fact-check (shown on the ballot)")
            b.markdown(md(f["final_text"] or "_removed: not found_"))
    st.caption(f"Generated {prov.get('generated_at', '')}")
