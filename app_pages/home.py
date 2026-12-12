"""Landing page (owner: C)."""

import base64
from datetime import date
from pathlib import Path

import streamlit as st

from pipeline.schema import list_elections, load_election
from ui_shared import PHOTO_CREDIT, VOTING_INFO

# Background photo on the hero card, embedded as a data URI so it needs no static-file serving.
# CSS is scoped to this container's key (.st-key-hero).
PHOTO = Path(__file__).resolve().parent.parent / "static" / "austin-waterfront-1600.jpg"
photo_uri = "data:image/jpeg;base64," + base64.b64encode(PHOTO.read_bytes()).decode()
st.html("""
<style>
.st-key-hero {
  background:
    linear-gradient(180deg, rgba(20, 14, 8, 0.62) 0%, rgba(20, 14, 8, 0.38) 55%, rgba(20, 14, 8, 0.70) 100%),
    url("PHOTO_URI") center 40% / cover no-repeat;
  border-radius: 1.25rem;
  padding: 4.5rem 3rem 3rem 3rem;
  min-height: 62vh;
  justify-content: center;
}
.st-key-hero h1, .st-key-hero p, .st-key-hero label, .st-key-hero [data-testid="stMarkdownContainer"] { color: #FFF8EE; }
.st-key-hero h1 { font-size: 3.4rem; line-height: 1.1; }
</style>
""".replace("PHOTO_URI", photo_uri))

# Today's (or the next) election, for the "polls are open" line.
upcoming = [e for e in list_elections() if e != "sample" and e >= date.today().isoformat()]
next_election = load_election(upcoming[0]) if upcoming else None

with st.container(key="hero", gap="medium"):
    if next_election and next_election.id in VOTING_INFO:
        info = VOTING_INFO[next_election.id]
        is_today = next_election.date == date.today().isoformat()
        when = "Today" if is_today else next_election.date
        st.markdown(f":orange-badge[:material/how_to_vote: {when}: {next_election.name.split(',')[0]}"
                    f"{' · polls open ' + info['hours'] if is_today else ''}]")
    st.title("Know what's on your Austin ballot.")
    st.markdown("Every race and proposition in plain English. Every claim cited to its source. "
                "Nothing ranked, nothing recommended.")
    with st.form("address", border=False):
        c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
        addr = c1.text_input("Your Austin street address", placeholder="e.g. 5800 Manchaca Rd, Austin, TX 78745")
        go = c2.form_submit_button("Show my ballot", icon=":material/arrow_forward:", type="primary", width="stretch")
    if go:
        st.session_state["prefill_address"] = addr
        st.switch_page("app_pages/ballot.py")
    if st.button("Or browse every race and proposition", icon=":material/list:", type="tertiary"):
        st.session_state["prefill_address"] = ""
        st.switch_page("app_pages/ballot.py")

st.space("medium")
cols = st.columns(3)
TILES = [
    (":material/translate:", "Plain English",
     "Official ballot wording side by side with a short, everyday explanation, including what a YES or NO vote actually does."),
    (":material/verified:", "Every claim cited",
     "Each statement links to its source and a verbatim quote. Our code checks every quote against the page it came from."),
    (":material/balance:", "Neutral by design",
     "Same questions for every candidate, listed alphabetically. If no source says it, we show \"not found\" instead of guessing."),
]
for col, (icon, title, body) in zip(cols, TILES):
    with col.container(border=True, height="stretch"):
        st.markdown(f"### {icon} {title}")
        st.markdown(body)

st.space("small")
with st.container(border=True):
    st.markdown("**How it works** · :material/travel_explore: Tavily finds and reads official City and County "
                "documents and local reporting → :material/auto_awesome: Claude explains them using only those "
                "sources → :material/fact_check: we verify every quote and drop anything unsupported.")

st.caption(PHOTO_CREDIT)
