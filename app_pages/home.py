"""Landing page (owner: C)."""

import base64
import math
import re
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from i18n import ui  # owner: Z (app-wide language)

from pipeline.schema import list_elections, load_election
from ui_shared import PHOTO_CREDIT, VOTING_INFO

# Polls run on Austin time; the server may not (Streamlit Cloud runs on UTC).
AUSTIN = ZoneInfo("America/Chicago")


def austin_now() -> datetime:
    return datetime.now(AUSTIN)


def poll_times(hours: str) -> tuple[time, time] | None:
    """'7 AM – 7 PM' -> (07:00, 19:00). None if the hours string can't be read."""
    found = re.findall(r"(\d{1,2})(?::(\d{2}))?\s*([AP])M", hours, re.IGNORECASE)
    if len(found) != 2:
        return None
    return tuple(time(int(h) % 12 + (12 if ap.upper() == "P" else 0), int(m or 0)) for h, m, ap in found)


def until(delta: timedelta) -> str:
    mins = math.ceil(delta.total_seconds() / 60)
    h, m = divmod(mins, 60)
    return f"{h}h {m:02d}m" if h else f"{m} min"


@st.fragment(run_every="60s")
def poll_countdown(election_date: str, hours: str) -> None:
    """Election-day countdown to polls opening/closing; reruns itself every minute."""
    times, now = poll_times(hours), austin_now()
    if not times or now.date().isoformat() != election_date:
        return
    opens, closes = (datetime.combine(now.date(), t, AUSTIN) for t in times)
    close_label = closes.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    if now < opens:
        st.markdown(f"### :material/schedule: {ui('polls_open_in', d=until(opens - now))}")
    elif now < closes:
        st.markdown(f"### :material/timer: {ui('polls_close_in', d=until(closes - now))}")
        st.caption(ui("in_line", t=close_label))
    else:
        st.markdown(f"### :material/schedule: {ui('polls_closed')}")
        st.caption(ui("in_line_closed", t=close_label))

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
today = austin_now().date().isoformat()
upcoming = [e for e in list_elections() if e != "sample" and e >= today]
next_election = load_election(upcoming[0]) if upcoming else None

with st.container(key="hero", gap="medium"):
    if next_election and next_election.id in VOTING_INFO:
        info = VOTING_INFO[next_election.id]
        is_today = next_election.date == today
        when = "Today" if is_today else next_election.date
        st.markdown(f":orange-badge[:material/how_to_vote: {when}: {next_election.name.split(',')[0]}"
                    f"{' · polls open ' + info['hours'] if is_today else ''}]")
        if is_today:
            poll_countdown(next_election.date, info["hours"])
    st.title(ui("home_title"))
    st.markdown(ui("home_tagline"))
    with st.form("address", border=False):
        c1, c2 = st.columns([4, 1], vertical_alignment="bottom")
        addr = c1.text_input(ui("your_address"), placeholder="e.g. 5800 Manchaca Rd, Austin, TX 78745")
        go = c2.form_submit_button(ui("show_ballot"), icon=":material/arrow_forward:", type="primary", width="stretch")
    if go:
        st.session_state["prefill_address"] = addr
        st.switch_page("app_pages/ballot.py")
    if st.button(ui("browse_all"), icon=":material/list:", type="tertiary"):
        st.session_state["prefill_address"] = ""
        st.switch_page("app_pages/ballot.py")
    if st.button(ui("personalize_cta"), icon=":material/person_pin:", type="secondary"):  # owner: Z
        if addr.strip():
            st.session_state["prefill_address"] = addr
        st.switch_page("app_pages/decoded.py")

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
