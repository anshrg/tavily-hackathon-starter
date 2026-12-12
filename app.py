"""Austin Ballot Decoder UI (owner: C). Reads only from cache/ via pipeline.schema.

Run: uv run streamlit run app.py
"""

from datetime import date
from urllib.parse import urlparse

import streamlit as st

from pipeline.schema import (
    ISSUES, CitedText, Election, Race, list_elections, load_candidate, load_election, load_proposition,
)

try:  # address -> council district (optional; the district dropdown works without it)
    from geo import council_district
except ImportError:
    council_district = None

NOT_FOUND = "_Not found in public sources_"

# Official voting-day facts, per election (votetravis.gov / votetexas.gov). Shown on or before election day.
VOTING_INFO = {
    "2026-12-12-runoff": {
        "hours": "7 AM – 7 PM",
        "where": "any polling site in Travis County",
        "links": [
            ("Polling places & election info", "https://votetravis.gov/current-election-information/current-election"),
            ("Check your registration & personal sample ballot", "https://votetravis.gov/voter-lookup/#VoterEligibilitySearch"),
            ("Full sample ballot (PDF)", "https://votetravis.gov/wp-content/uploads/GR26-Bedsheet-Ballot_FINAL_UPDATED.pdf"),
            ("What ID to bring", "https://www.votetexas.gov/voting/need-id.html"),
        ],
        "phone": "(512) 238-8683",
    },
}

st.set_page_config(page_title="Austin Ballot Decoder", layout="wide")
st.title("Austin Ballot Decoder")
st.caption("Plain-English, cited, neutral. Official ballot: [votetravis.gov](https://votetravis.gov)")


# ---------- small rendering helpers ----------

def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def sources(ct: CitedText) -> None:
    """Compact source links under a claim, with the verbatim supporting quotes in a popover."""
    if not ct.citations:
        return
    links = " · ".join(f"[{domain(c.url)}]({c.url})" for c in ct.citations)
    left, right = st.columns([4, 1])
    left.caption(f"Sources: {links}")
    with right.popover("Quotes", use_container_width=True):
        for c in ct.citations:
            st.markdown(f"> {c.quote}")
            st.caption(f"[{c.title or domain(c.url)}]({c.url})")


def cited(ct: CitedText, label: str | None = None) -> None:
    body = ct.text or NOT_FOUND
    st.markdown(f"**{label}** {body}" if label else body)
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
        f"**Voting {when}?** Polls are open **{info['hours']}**, and you can vote at **{info['where']}**. "
        f"Bring an accepted photo ID.  \n{links}  \nQuestions: Travis County Elections {info['phone']}"
    )


def pick_races(races: list[Race]) -> list[Race]:
    """'What's on my ballot?' Filter council races by address lookup or district dropdown."""
    districts = sorted(d for r in races if (d := district_of(r)) is not None)
    if not districts:
        return races
    st.markdown("#### What's on my ballot?")
    c1, c2 = st.columns([3, 2])
    district = None
    if council_district:
        addr = c1.text_input("Your Austin street address", placeholder="e.g. 301 W 2nd St, Austin, TX 78701")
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
        st.info(f"**District {district} has no council race on this ballot.** "
                f"This election's council races are in District{'s' if len(districts) > 1 else ''} {others}.")
    return mine


def race_section(eid: str, race: Race) -> None:
    st.markdown(f"### {race.office}")
    if race.source:
        st.caption(f"Ballot source: [{race.source.title or domain(race.source.url)}]({race.source.url})")
    cands = [c for cid in race.candidate_ids if (c := load_candidate(eid, cid))]
    if not cands:
        if race.candidate_names:
            cols = st.columns(len(race.candidate_names))
            for col, name in zip(cols, race.candidate_names):
                col.markdown(f"**{name}**")
            st.caption("Candidates listed alphabetically by last name. Cited positions are being researched.")
        else:
            st.info("No candidate records yet.")
        return
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            st.markdown(f"**{c.name}**" + (f" · [campaign site]({c.website})" if c.website else ""))
            cited(c.background)
    for issue, label in ISSUES.items():
        st.markdown(f"**{label}**")
        cols = st.columns(len(cands))
        for col, c in zip(cols, cands):
            pos = next(s.position for s in c.stances if s.issue == issue)
            with col:
                cited(pos)
    st.markdown("**Endorsements**")
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            cited(c.endorsements)
    with st.expander("How we researched these candidates"):
        for c in cands:
            st.markdown(f"**{c.name}** · generated {c.generated_at}")
            for s in c.sources_searched:
                st.caption(f"[{s}]({s})" if s.startswith("http") else s)


def proposition_section(eid: str, pid: str) -> None:
    p = load_proposition(eid, pid)
    if not p:
        return
    st.markdown(f"### {p.title}")
    left, right = st.columns(2)
    left.markdown("**Official ballot wording**")
    left.write(p.official_text)
    with right:
        st.markdown("**In plain English**")
        cited(p.plain_english)
        cited(p.yes_means, "YES means:")
        cited(p.no_means, "NO means:")
        cited(p.fiscal_impact, "Cost:")
        cited(p.supporters, "Supporters:")
        cited(p.opponents, "Opponents:")


# ---------- page ----------

elections = list_elections()
default = next((i for i, e in enumerate(elections) if e != "sample" and e >= date.today().isoformat()), 0)
eid = st.selectbox("Election", elections, index=default)
election = load_election(eid)
st.subheader(f"{election.name} · {election.date}")
st.caption(f"Official election information: [{domain(election.official_url)}]({election.official_url})")
voting_box(election)

tabs = []
if election.races:
    tabs.append(("races", f"Races ({len(election.races)})"))
if election.proposition_ids:
    tabs.append(("props", f"Propositions ({len(election.proposition_ids)})"))

for (kind, _), tab in zip(tabs, st.tabs([label for _, label in tabs]) if tabs else []):
    with tab:
        if kind == "races":
            for race in pick_races(election.races):
                race_section(eid, race)
        else:
            pids = election.proposition_ids
            titles = {pid: (p.title if (p := load_proposition(eid, pid)) else pid) for pid in pids}
            jump = st.selectbox("Jump to", ["All propositions"] + pids, format_func=lambda x: titles.get(x, x))
            for pid in (pids if jump == "All propositions" else [jump]):
                proposition_section(eid, pid)

if not tabs:
    st.info("Nothing on this ballot yet.")

st.divider()
st.caption(
    "Every statement above links to the source it came from; each quote was checked against the "
    "fetched page. \"Not found\" means no public source we found said it. This tool does not rank "
    "or recommend candidates or votes. Always confirm with the official ballot at votetravis.gov."
)
