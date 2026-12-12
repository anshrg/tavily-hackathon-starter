"""Austin Ballot Decoder UI (stub, owner: C). Reads only from cache/ via pipeline.schema.

Run: uv run streamlit run app.py
"""

import streamlit as st

from pipeline.schema import ISSUES, list_elections, load_candidate, load_election, load_proposition

st.set_page_config(page_title="Austin Ballot Decoder", layout="wide")
st.title("Austin Ballot Decoder")
st.caption("Plain-English, cited, neutral. Official ballot: votetravis.gov")

eid = st.selectbox("Election", list_elections())
election = load_election(eid)
st.subheader(f"{election.name} · {election.date}")

for race in election.races:
    st.markdown(f"### {race.office}")
    cands = [c for cid in race.candidate_ids if (c := load_candidate(eid, cid))]
    if not cands:
        st.info("No candidate records yet.")
        continue
    cols = st.columns(len(cands))
    for col, c in zip(cols, cands):
        with col:
            st.markdown(f"**{c.name}**")
            st.write(c.background.text or "_Not found_")
    for issue, label in ISSUES.items():
        st.markdown(f"**{label}**")
        cols = st.columns(len(cands))
        for col, c in zip(cols, cands):
            pos = next(s.position for s in c.stances if s.issue == issue)
            with col:
                st.write(pos.text or "_Not found in public sources_")
                for cit in pos.citations:
                    st.caption(f"[{cit.title or cit.url}]({cit.url})")

for pid in election.proposition_ids:
    p = load_proposition(eid, pid)
    if not p:
        continue
    st.markdown(f"### {p.title}")
    left, right = st.columns(2)
    left.markdown("**Official ballot wording**")
    left.write(p.official_text)
    right.markdown("**In plain English**")
    right.write(p.plain_english.text or "_Not found_")
    right.write(f"**YES means:** {p.yes_means.text or '—'}")
    right.write(f"**NO means:** {p.no_means.text or '—'}")
