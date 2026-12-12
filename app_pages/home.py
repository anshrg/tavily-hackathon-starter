"""Landing page (owner: C)."""

import base64
import math
import re
from html import escape
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from i18n import tr, ui  # owner: Z (app-wide language)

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

# ---------- photos ----------
STATIC = Path(__file__).resolve().parent.parent / "static"
# Supporting photos (Wikimedia Commons, free licenses). A photo is shown only if its file exists AND it has a
# credit line, so a missing image degrades to text instead of breaking the page.
PHOTOS = {
    "city-hall": ("home-city-hall.jpg",
                  "Photo: Austin City Hall by ajay_suresh, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0), via "
                  "[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Austin_City_Hall_(54987519110).jpg)"),
    "library": ("home-library.jpg",
                "Photo: Austin Central Library by ajay_suresh, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0), via "
                "[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Austin_Central_Library_-_Shoal_Creek_(54987420998).jpg)"),
    "voting": ("home-voting.jpg",
               "Photo: voting booths at a polling place by Lorie Shaull, [CC BY 2.0](https://creativecommons.org/licenses/by/2.0), via "
               "[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Voting_booths_inside_Combined_Polling_Place_Zion_Lutheran_Church_in_Grand_Rapids,_Minnesota_on_Election_Day_(53317086671).jpg)"),
    "capitol": ("home-capitol.jpg",
                "Photo: Congress Avenue and the Texas Capitol by boklm, [CC0](https://creativecommons.org/publicdomain/zero/1.0/), via "
                "[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:P01_Austin,_Texas_06.jpg)"),
}


def has_photo(slug: str) -> bool:
    name, credit = PHOTOS[slug]
    return bool(credit) and (STATIC / name).exists()


def photo(slug: str) -> None:
    """Render a supporting photo if we have it (and its credit)."""
    if has_photo(slug):
        st.image(str(STATIC / PHOTOS[slug][0]), width="stretch")


# Hero background, embedded as a data URI so it needs no static-file serving.
# All CSS is scoped to keyed containers (.st-key-*), so it cannot leak into other pages.
# The app is shown on a black background, so pick the accent from the active theme (values from .streamlit/config.toml).
DARK = (st.context.theme.type or "dark") == "dark"
ACCENT = "#E0703A" if DARK else "#C2410C"
photo_uri = "data:image/jpeg;base64," + base64.b64encode((STATIC / "austin-waterfront-1600.jpg").read_bytes()).decode()
st.html("""
<style>
/* Hero: the skyline photo with the content anchored low-left, like a caption over the lake. */
.st-key-hero {
  background:
    linear-gradient(100deg, rgba(18, 12, 6, 0.80) 0%, rgba(18, 12, 6, 0.55) 45%, rgba(18, 12, 6, 0.10) 80%),
    linear-gradient(0deg, rgba(18, 12, 6, 0.55) 0%, rgba(18, 12, 6, 0) 45%),
    url("PHOTO_URI") center 42% / cover no-repeat;
  border-radius: 1.5rem;
  padding: 3.5rem 3.25rem 2.75rem;
  min-height: 600px;
  justify-content: flex-end;
  border: 1px solid rgba(255, 248, 238, 0.08);
  box-shadow: 0 24px 60px -30px rgba(0, 0, 0, 0.6);
}
.st-key-hero > div { max-width: 46rem; }
.st-key-hero h1, .st-key-hero h3, .st-key-hero p, .st-key-hero label,
.st-key-hero [data-testid="stMarkdownContainer"], .st-key-hero [data-testid="stCaptionContainer"] { color: #FFF8EE; }
.st-key-hero [data-testid="stCaptionContainer"] p { color: rgba(255, 248, 238, 0.82); }
.st-key-hero h1 {
  font-size: clamp(2.4rem, 5.2vw, 4.1rem); line-height: 1.06; letter-spacing: -0.008em;
  font-variation-settings: "opsz" 144; padding-bottom: 0.25rem; text-wrap: balance;
}
.st-key-hero h3 { font-size: 1.35rem; padding: 0; }
.st-key-hero p { font-size: 1.12rem; line-height: 1.55; max-width: 38rem; }
/* Election-day pill: solid, so it stays readable over any part of the photo. */
.hero-pill {
  display: inline-block; max-width: 100%; padding: 0.38rem 0.95rem 0.38rem 0.75rem; line-height: 1.45;
  border-radius: 1.2rem; background: #FFF8EE; color: #1F1A14; font-size: 0.92rem; font-weight: 500;
}
.hero-pill .dot { display: inline-block; vertical-align: 0.05em; margin-right: 0.5rem;
  width: 0.55rem; height: 0.55rem; border-radius: 50%; background: #C2410C;
  box-shadow: 0 0 0 0.22rem rgba(194, 65, 12, 0.25); }
.hero-pill b { font-weight: 650; }
/* Address form: a frosted slip sitting on the photo, readable in light and dark mode. */
.st-key-hero [data-testid="stForm"] {
  background: rgba(18, 12, 6, 0.48); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 248, 238, 0.18); border-radius: 1.1rem; padding: 1rem 1.1rem 1.1rem;
}
.st-key-hero [data-testid="stForm"] label p { font-weight: 600; font-size: 0.98rem; }
.st-key-browse_all button p { color: #FFF8EE; text-decoration: underline; text-underline-offset: 0.25em;
  text-decoration-color: rgba(255, 248, 238, 0.45); }
.st-key-browse_all button:hover p { text-decoration-color: #FFF8EE; }
/* Secondary hero buttons (e.g. the "For you" entry point): outlined glass, readable on the photo. */
.st-key-hero [data-testid="stBaseButton-secondary"] {
  background: rgba(255, 248, 238, 0.10); border: 1px solid rgba(255, 248, 238, 0.55); color: #FFF8EE;
}
.st-key-hero [data-testid="stBaseButton-secondary"]:hover { background: rgba(255, 248, 238, 0.20); border-color: #FFF8EE; }
.st-key-hero [data-testid="stBaseButton-secondary"] p, .st-key-hero [data-testid="stBaseButton-secondary"] span { color: #FFF8EE; }

/* Feature photos: same crop and radius, no card chrome; the photo carries the column. */
.st-key-features [data-testid="stImage"] img, .st-key-how [data-testid="stImage"] img {
  border-radius: 1rem; aspect-ratio: 3 / 2; object-fit: cover; width: 100%;
}
.st-key-features h3 { padding-top: 0.6rem; }
.st-key-features p { color: inherit; line-height: 1.6; max-width: 34rem; }
.st-key-how [data-testid="stImage"] img { aspect-ratio: 4 / 5; }

/* How it works: a real sequence, so it gets numbers. */
.steps { list-style: none; margin: 0.5rem 0 0; padding: 0; counter-reset: step; }
.steps li { counter-increment: step; display: grid; grid-template-columns: 3.25rem 1fr; column-gap: 1rem;
  padding: 1.15rem 0; border-top: 1px solid rgba(122, 114, 104, 0.28); }
.steps li:last-child { border-bottom: 1px solid rgba(122, 114, 104, 0.28); }
.steps li::before { content: counter(step); grid-row: span 2; font-family: "Fraunces", serif;
  font-size: 2.6rem; line-height: 1; font-weight: 500; color: ACCENT; font-variation-settings: "opsz" 144; }
.steps strong { font-family: "Fraunces", serif; font-size: 1.2rem; font-weight: 600; }
.steps span { line-height: 1.6; opacity: 0.85; }

@media (max-width: 640px) {
  .st-key-hero { padding: 2rem 1.25rem 1.5rem; min-height: 520px; border-radius: 1.1rem; }
  .st-key-hero p { font-size: 1rem; }
  .st-key-how [data-testid="stImage"] img { aspect-ratio: 3 / 2; }
}
</style>
""".replace("PHOTO_URI", photo_uri).replace("ACCENT", ACCENT))

# Today's (or the next) election, for the "polls are open" line.
today = austin_now().date().isoformat()
upcoming = [e for e in list_elections() if e != "sample" and e >= today]
next_election = load_election(upcoming[0]) if upcoming else None
info = VOTING_INFO.get(next_election.id) if next_election else None

# ---------- hero ----------
with st.container(key="hero", gap="medium"):
    if next_election and info:
        is_today = next_election.date == today
        when = "Today" if is_today else next_election.date
        hours = f" · polls open {escape(info['hours'])}" if is_today else ""
        st.html(f'<span class="hero-pill"><span class="dot"></span><b>{escape(when)}:</b> '
                f'{escape(next_election.name.split(",")[0])}{hours}</span>')
        if is_today:
            poll_countdown(next_election.date, info["hours"])
    st.title(ui("home_title"))
    st.markdown(ui("home_tagline"))
    with st.form("address", border=False):
        c1, c2 = st.columns([3, 1.5], vertical_alignment="bottom")
        addr = c1.text_input(ui("your_address"), placeholder="e.g. 5800 Manchaca Rd, Austin, TX 78745")
        go = c2.form_submit_button(ui("show_ballot"), icon=":material/arrow_forward:", type="primary", width="stretch")
    if go:
        st.session_state["prefill_address"] = addr
        st.switch_page("app_pages/ballot.py")
    if st.button(ui("browse_all"), icon=":material/list:", type="tertiary", key="browse_all"):
        st.session_state["prefill_address"] = ""
        st.switch_page("app_pages/ballot.py")
    if st.button(ui("personalize_cta"), icon=":material/person_pin:", type="secondary"):  # owner: Z
        if addr.strip():
            st.session_state["prefill_address"] = addr
        st.switch_page("app_pages/decoded.py")

# ---------- what you get ----------
st.space("large")
TILES = [
    ("city-hall", ":material/translate:", "Plain English",
     "Official ballot wording side by side with a short, everyday explanation, including what a YES or NO vote actually does."),
    ("library", ":material/verified:", "Every claim cited",
     "Each statement links to its source and a verbatim quote. Our code checks every quote against the page it came from."),
    ("voting", ":material/balance:", "Neutral by design",
     "Same questions for every candidate, listed alphabetically. If no source says it, we show \"not found\" instead of guessing."),
]
with st.container(key="features"):
    for col, (slug, icon, title, body) in zip(st.columns(3, gap="large"), TILES):
        with col:
            photo(slug)
            st.markdown(f"### {icon} {title}")
            st.markdown(body)

# ---------- how it works ----------
st.space("large")
with st.container(key="how"):
    if has_photo("capitol"):
        left, right = st.columns([5, 7], gap="large", vertical_alignment="center")
        with left:
            photo("capitol")
    else:
        right = st.container()
    with right:
        st.header("How it works", anchor=False)
        st.html("""
<ol class="steps">
  <li><strong>Tavily finds the sources</strong>
      <span>It searches and reads official City of Austin and Travis County documents, plus local reporting.</span></li>
  <li><strong>Claude explains them</strong>
      <span>Plain-English summaries written only from those sources, with the same questions for every candidate.</span></li>
  <li><strong>We check every quote</strong>
      <span>Each quote is matched against the page it came from. Anything unsupported is dropped or shown as "not found".</span></li>
</ol>
""")
        if next_election and info and next_election.date >= today:
            st.space("small")
            links = " · ".join(f"[{label}]({url})" for label, url in info["links"])
            st.markdown(f"**{ui('voting_today') if next_election.date == today else ui('voting_on', d=next_election.date)}** "
                        f"{ui('polls_open', h=info['hours'], w=tr(info['where']))}  \n{links}  \n"
                        f"{ui('questions')}: Travis County Elections {info['phone']}")

# ---------- credits ----------
st.space("medium")
credits = [PHOTO_CREDIT] + [PHOTOS[s][1] for s in PHOTOS if has_photo(s)]
st.caption("  \n".join(credits))
