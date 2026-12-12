"""Ballot page (owner: C). Reads only from cache/ via pipeline.schema. Entry point: app.py"""

from datetime import date
from urllib.parse import urlparse

import streamlit as st

from ui_shared import VOTING_INFO
from i18n import lang, tr, ui  # owner: Z (app-wide language)
from provenance_ui import kind_badge, load_provenance, md, render_provenance
from pipeline.schema import (
    ISSUES, CitedText, Election, Race, list_elections, load_candidate, load_election, load_proposition,
)

try:  # address -> council district (optional; the district dropdown works without it)
    from geo import council_district
except ImportError:
    council_district = None

NOT_FOUND = f":gray-badge[{ui('not_found')}]"

st.title(ui("ballot_title"))
st.markdown(ui("ballot_tagline"))
st.page_link("app_pages/decoded.py", label=ui("personalize_cta"), icon=":material/person_pin:")  # owner: Z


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
    left.caption(f"{ui('sources')}: {links}")
    with right.popover(ui("quotes"), icon=":material/format_quote:", width="stretch"):
        for c in ct.citations:
            st.markdown(f"> {md(c.quote)}")
            st.caption(f"{kind_badge(c.url)} [{md(c.title or domain(c.url))}]({c.url})")


def cited(ct: CitedText, label: str | None = None) -> None:
    body = md(tr(ct.text)) if ct.text else NOT_FOUND
    st.markdown(f"{label} {body}" if label else body)
    sources(ct)


def district_of(race: Race) -> int | None:
    return int(race.id.removeprefix("council-d")) if race.id.startswith("council-d") else None


# ---------- sections ----------

def voting_box(election: Election) -> None:
    info = VOTING_INFO.get(election.id)
    if not info or date.fromisoformat(election.date) < date.today():
        return
    is_today = date.fromisoformat(election.date) == date.today()
    links = " · ".join(f"[{label}]({url})" for label, url in info["links"])
    st.success(
        f"{ui('polls_open', h=info['hours'], w=tr(info['where']))}  \n{links}  \n"
        f"{ui('questions')}: Travis County Elections {info['phone']}",
        title=ui("voting_today") if is_today else ui("voting_on", d=election.date), icon=":material/how_to_vote:",
    )


def pick_races(races: list[Race]) -> list[Race]:
    """'What's on my ballot?' Filter council races by address lookup or district dropdown."""
    districts = sorted(d for r in races if (d := district_of(r)) is not None)
    if not districts:
        return races
    st.subheader(ui("whats_on"), icon=":material/home_pin:")
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    district = None
    if council_district:
        addr = c1.text_input(ui("your_address"), value=st.session_state.get("prefill_address", ""),
                             placeholder="e.g. 301 W 2nd St, Austin, TX 78701")
        if addr.strip():
            with st.spinner(ui("looking_up")):
                district, msg = council_district(addr)
            (st.caption if district else st.warning)(msg)
    choice = c2.selectbox(ui("or_district"), [None] + list(range(1, 11)),
                          format_func=lambda d: ui("all_races") if d is None else ui("district", d=d))
    if district is None and choice is not None:
        district = choice
    if district is None:
        return races
    mine = [r for r in races if district_of(r) == district]
    if not mine:
        others = ", ".join(str(d) for d in districts)
        st.info(ui("races_in", ds=others), title=ui("no_race_title", d=district), icon=":material/info:")
    return mine


def race_section(eid: str, race: Race) -> None:
    with st.container(border=True):
        _race_body(eid, race)


def _race_body(eid: str, race: Race) -> None:
    st.subheader(tr(race.office), icon=":material/account_balance:")
    if race.source:
        st.caption(f"{ui('ballot_source')}: [{race.source.title or domain(race.source.url)}]({race.source.url})")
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
                st.caption(f"[:material/language: {ui('campaign_site')}]({c.website})")
            cited(c.background)
    for issue in ISSUES:
        st.markdown(f":orange-badge[{ui(issue)}]")
        cols = st.columns(len(cands))
        for col, c in zip(cols, cands):
            pos = next(s.position for s in c.stances if s.issue == issue)
            with col:
                cited(pos)
    st.markdown(f":orange-badge[{ui('endorsements')}]")
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            cited(c.endorsements)
    with st.expander(ui("how_researched"), icon=":material/travel_explore:"):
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
            st.caption(f":material/description: {ui('official_wording')}")
            st.markdown(f"_{md(tr(p.official_text))}_")
            if lang() != "en" and ui("translated_note"):
                st.caption(ui("translated_note"))
        with right:
            st.caption(f":material/translate: {ui('plain')}")
            cited(p.plain_english)
            cited(p.yes_means, f":blue-badge[{ui('yes')}]")
            cited(p.no_means, f":violet-badge[{ui('no')}]")
            cited(p.fiscal_impact, f":gray-badge[:material/payments: {ui('cost')}]")
            cited(p.supporters, f":gray-badge[{ui('supporters')}]")
            cited(p.opponents, f":gray-badge[{ui('opponents')}]")
        if prov := load_provenance(eid, pid):
            with st.expander(ui("how_decoded"),
                             icon=":material/travel_explore:"):
                render_provenance(prov)


# ---------- page ----------

elections = [e for e in list_elections() if e != "sample"] or list_elections()
names = {e: load_election(e).name for e in elections}
default = next((i for i, e in enumerate(elections) if e >= date.today().isoformat()), 0)
if st.session_state.get("ballot_eid") not in elections:
    st.session_state["ballot_eid"] = elections[default]
eid = st.selectbox(ui("election"), elections, format_func=names.get, key="ballot_eid")
election = load_election(eid)
# Today's runoff has no propositions; point to the most recent election that does (owner: Z).
with_props = [e for e in elections if load_election(e).proposition_ids]
if not election.proposition_ids and with_props:
    other = with_props[-1]
    hint, go_btn = st.columns([3, 1], vertical_alignment="center")
    hint.info(ui("props_elsewhere", n=len(load_election(other).proposition_ids), name=names[other]),
              icon=":material/gavel:")
    go_btn.button(ui("show_props"), icon=":material/arrow_forward:", type="primary", width="stretch",
                  on_click=lambda: st.session_state.update(ballot_eid=other))
st.caption(f":material/calendar_month: {election.date} · {ui('official_info')}: "
           f"[{domain(election.official_url)}]({election.official_url})")
voting_box(election)

tabs = []
if election.races:
    tabs.append(("races", f":material/groups: {ui('races_tab', n=len(election.races))}"))
if election.proposition_ids:
    tabs.append(("props", f":material/gavel: {ui('props_tab', n=len(election.proposition_ids))}"))

for (kind, _), tab in zip(tabs, st.tabs([label for _, label in tabs]) if tabs else []):
    with tab:
        if kind == "races":
            for race in pick_races(election.races):
                race_section(eid, race)
        else:
            pids = election.proposition_ids
            titles = {pid: (p.title if (p := load_proposition(eid, pid)) else pid) for pid in pids}
            with st.container(border=True):
                st.markdown(f"**{ui('on_ballot')}**")
                cols = st.columns(2)
                half = (len(pids) + 1) // 2
                for i, pid in enumerate(pids):
                    cols[i // half].markdown(f"[{titles[pid]}](#{pid})")
            for pid in pids:
                proposition_section(eid, pid)

if not tabs:
    st.info(ui("nothing"))

st.space("medium")
st.caption(f":material/verified: {ui('footer')}")
