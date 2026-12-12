"""Ballot page (owner: C). Reads only from cache/ via pipeline.schema. Entry point: app.py"""

from datetime import date
from urllib.parse import urlparse

import streamlit as st

from ui_shared import VOTING_INFO
from provenance_ui import kind_badge, load_provenance, md, render_provenance
from pipeline.schema import (
    ISSUES, CitedText, Election, Race, list_elections, load_candidate, load_election, load_proposition,
)

try:  # address -> council district (optional; the district dropdown works without it)
    from geo import council_district
except ImportError:
    council_district = None

NOT_FOUND = ":gray-badge[Not found in public sources]"

st.title("Your ballot, decoded")
st.markdown("Plain English. Every claim is cited, and nothing is ranked or recommended.")


# ---------- small rendering helpers ----------

def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def sources(ct: CitedText) -> None:
    """Compact source links under a claim, with the verbatim supporting quotes in a popover."""
    if not ct.citations:
        return
    first: dict[str, str] = {}  # one entry per site; every quote is still listed in the popover
    for c in ct.citations:
        first.setdefault(domain(c.url), c.url)
    links = " · ".join(f"{kind_badge(u)} [{d}]({u})" for d, u in first.items())
    left, right = st.columns([4, 1])
    left.caption(f"Sources: {links}")
    with right.popover("Quotes", icon=":material/format_quote:", width="stretch"):
        for c in ct.citations:
            st.markdown(f"> {md(c.quote)}")
            st.caption(f"{kind_badge(c.url)} [{md(c.title or domain(c.url))}]({c.url})")


def cited(ct: CitedText, label: str | None = None) -> None:
    body = md(ct.text) if ct.text else NOT_FOUND
    st.markdown(f"{label} {body}" if label else body)
    sources(ct)


def district_of(race: Race) -> int | None:
    return int(race.id.removeprefix("council-d")) if race.id.startswith("council-d") else None


# ---------- sections ----------

def voting_box(election: Election) -> None:
    info = VOTING_INFO.get(election.id)
    if not info or date.fromisoformat(election.date) < date.today():
        return
    when = "today" if date.fromisoformat(election.date) == date.today() else f"on {election.date}"
    links = " · ".join(f"[{label}]({url})" for label, url in info["links"])
    st.success(
        f"Polls are open **{info['hours']}**, and you can vote at **{info['where']}**. "
        f"Bring an accepted photo ID.  \n{links}  \nQuestions: Travis County Elections {info['phone']}",
        title=f"Voting {when}?", icon=":material/how_to_vote:",
    )


def pick_races(races: list[Race]) -> list[Race]:
    """'What's on my ballot?' Filter council races by address lookup or district dropdown."""
    districts = sorted(d for r in races if (d := district_of(r)) is not None)
    if not districts:
        return races
    st.subheader("What's on my ballot?", icon=":material/home_pin:")
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    district = None
    if council_district:
        addr = c1.text_input("Your Austin street address", value=st.session_state.get("prefill_address", ""),
                             placeholder="e.g. 301 W 2nd St, Austin, TX 78701")
        if addr.strip():
            with st.spinner("Looking up your council district…"):
                district, msg = council_district(addr)
            (st.caption if district else st.warning)(msg)
    choice = c2.selectbox("…or pick your council district", ["All races"] + [f"District {d}" for d in range(1, 11)])
    if district is None and choice != "All races":
        district = int(choice.split()[-1])
    if district is None:
        return races
    mine = [r for r in races if district_of(r) == district]
    if not mine:
        others = ", ".join(str(d) for d in districts)
        st.info(f"This election's council races are in District{'s' if len(districts) > 1 else ''} {others}.",
                title=f"District {district} has no council race on this ballot", icon=":material/info:")
    return mine


def race_section(eid: str, race: Race) -> None:
    with st.container(border=True):
        _race_body(eid, race)


def _race_body(eid: str, race: Race) -> None:
    st.subheader(race.office, icon=":material/account_balance:")
    if race.source:
        st.caption(f"Ballot source: [{race.source.title or domain(race.source.url)}]({race.source.url})")
    cands = [c for cid in race.candidate_ids if (c := load_candidate(eid, cid))]
    if not cands:
        if race.candidate_names:
            cols = st.columns(len(race.candidate_names))
            for col, name in zip(cols, race.candidate_names):
                col.markdown(f"#### {name}")
            st.caption("Candidates listed alphabetically by last name. Cited positions are being researched.")
        else:
            st.info("No candidate records yet.")
        return
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            st.markdown(f"#### {c.name}")
            if c.website:
                st.caption(f"[:material/language: Campaign site]({c.website})")
            cited(c.background)
    for issue, label in ISSUES.items():
        st.markdown(f":orange-badge[{label}]")
        cols = st.columns(len(cands))
        for col, c in zip(cols, cands):
            pos = next(s.position for s in c.stances if s.issue == issue)
            with col:
                cited(pos)
    st.markdown(":orange-badge[Endorsements]")
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            cited(c.endorsements)
    with st.expander("How we researched these candidates", icon=":material/travel_explore:"):
        for c in cands:
            st.markdown(f"**{c.name}** · generated {c.generated_at}")
            for s in c.sources_searched:
                st.caption(f"[{s}]({s})" if s.startswith("http") else s)


def proposition_section(eid: str, pid: str) -> None:
    p = load_proposition(eid, pid)
    if not p:
        return
    with st.container(border=True):
        st.subheader(p.title, icon=":material/gavel:", anchor=pid)
        left, right = st.columns(2, gap="large")
        with left:
            st.caption(":material/description: Official ballot wording")
            st.markdown(f"_{md(p.official_text)}_")
        with right:
            st.caption(":material/translate: In plain English")
            cited(p.plain_english)
            cited(p.yes_means, ":blue-badge[A YES vote]")
            cited(p.no_means, ":violet-badge[A NO vote]")
            cited(p.fiscal_impact, ":gray-badge[:material/payments: Cost]")
            cited(p.supporters, ":gray-badge[Supporters]")
            cited(p.opponents, ":gray-badge[Opponents]")
        if prov := load_provenance(eid, pid):
            with st.expander("How we decoded this: every Tavily search, page and quote check",
                             icon=":material/travel_explore:"):
                render_provenance(prov)


# ---------- page ----------

elections = [e for e in list_elections() if e != "sample"] or list_elections()
names = {e: load_election(e).name for e in elections}
default = next((i for i, e in enumerate(elections) if e >= date.today().isoformat()), 0)
eid = st.selectbox("Election", elections, index=default, format_func=names.get)
election = load_election(eid)
st.caption(f":material/calendar_month: {election.date} · Official election information: "
           f"[{domain(election.official_url)}]({election.official_url})")
voting_box(election)

tabs = []
if election.races:
    tabs.append(("races", f":material/groups: Races ({len(election.races)})"))
if election.proposition_ids:
    tabs.append(("props", f":material/gavel: Propositions ({len(election.proposition_ids)})"))

for (kind, _), tab in zip(tabs, st.tabs([label for _, label in tabs]) if tabs else []):
    with tab:
        if kind == "races":
            for race in pick_races(election.races):
                race_section(eid, race)
        else:
            pids = election.proposition_ids
            titles = {pid: (p.title if (p := load_proposition(eid, pid)) else pid) for pid in pids}
            with st.container(border=True):
                st.markdown("**On this ballot**")
                cols = st.columns(2)
                half = (len(pids) + 1) // 2
                for i, pid in enumerate(pids):
                    cols[i // half].markdown(f"[{titles[pid]}](#{pid})")
            for pid in pids:
                proposition_section(eid, pid)

if not tabs:
    st.info("Nothing on this ballot yet.")

st.space("medium")
st.caption(
    ":material/verified: Every statement above links to the source it came from; each quote was checked against the "
    "fetched page. \"Not found\" means no public source we found said it. This tool does not rank "
    "or recommend candidates or votes. Always confirm with the official ballot at votetravis.gov."
)
