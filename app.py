"""Austin Ballot Decoder UI (owner: C). Reads only from cache/ via pipeline.schema.

Run: uv run streamlit run app.py
"""

from urllib.parse import urlparse

import streamlit as st

from pipeline.schema import (
    ISSUES, CitedText, list_elections, load_candidate, load_election, load_proposition,
)

NOT_FOUND = "_Not found in public sources_"

st.set_page_config(page_title="Austin Ballot Decoder", layout="wide")
st.title("Austin Ballot Decoder")
st.caption("Plain-English, cited, neutral. Official ballot: [votetravis.gov](https://votetravis.gov)")


def domain(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.")


def sources(ct: CitedText, key: str) -> None:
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


def cited(ct: CitedText, key: str, label: str | None = None) -> None:
    body = ct.text or NOT_FOUND
    st.markdown(f"**{label}** {body}" if label else body)
    sources(ct, key)


eid = st.selectbox("Election", list_elections())
election = load_election(eid)
st.subheader(f"{election.name} · {election.date}")
st.caption(f"Official election information: [{domain(election.official_url)}]({election.official_url})")

for race in election.races:
    st.markdown(f"### {race.office}")
    if race.source:
        st.caption(f"Ballot source: [{race.source.title or domain(race.source.url)}]({race.source.url})")
    cands = [c for cid in race.candidate_ids if (c := load_candidate(eid, cid))]
    if not cands:
        st.info("No candidate records yet.")
        continue
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            st.markdown(f"**{c.name}**" + (f" · [campaign site]({c.website})" if c.website else ""))
            cited(c.background, f"{c.id}-bg")
    for issue, label in ISSUES.items():
        st.markdown(f"**{label}**")
        cols = st.columns(len(cands))
        for col, c in zip(cols, cands):
            pos = next(s.position for s in c.stances if s.issue == issue)
            with col:
                cited(pos, f"{c.id}-{issue}")
    st.markdown("**Endorsements**")
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            cited(c.endorsements, f"{c.id}-end")
    with st.expander("How we researched these candidates"):
        for c in cands:
            st.markdown(f"**{c.name}** · generated {c.generated_at}")
            for s in c.sources_searched:
                st.caption(f"[{s}]({s})" if s.startswith("http") else s)

for pid in election.proposition_ids:
    p = load_proposition(eid, pid)
    if not p:
        continue
    st.markdown(f"### {p.title}")
    left, right = st.columns(2)
    left.markdown("**Official ballot wording**")
    left.write(p.official_text)
    with right:
        st.markdown("**In plain English**")
        cited(p.plain_english, f"{pid}-pe")
        cited(p.yes_means, f"{pid}-yes", "YES means:")
        cited(p.no_means, f"{pid}-no", "NO means:")
        cited(p.fiscal_impact, f"{pid}-fiscal", "Cost:")
        cited(p.supporters, f"{pid}-for", "Supporters:")
        cited(p.opponents, f"{pid}-against", "Opponents:")

st.divider()
st.caption(
    "Every statement above links to the source it came from; each quote was checked against the "
    "fetched page. \"Not found\" means no public source we found said it. This tool does not rank "
    "or recommend candidates or votes. Always confirm with the official ballot at votetravis.gov."
)
