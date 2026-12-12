"""Austin Ballot Decoder: entry point (owner: C).

Run: uv run streamlit run app.py
"""

import streamlit as st

st.set_page_config(page_title="Austin Ballot Decoder", page_icon=":material/how_to_vote:", layout="wide")

home = st.Page("app_pages/home.py", title="Home", icon=":material/home:", default=True)
ballot = st.Page("app_pages/ballot.py", title="Your ballot", icon=":material/how_to_vote:")
decoded = st.Page("app_pages/decoded.py", title="For you", icon=":material/person_pin:")  # owner: Z
ask = st.Page("app_pages/ask.py", title="Ask your ballot", icon=":material/forum:")  # owner: X
how = st.Page("app_pages/how.py", title="How it works", icon=":material/account_tree:")  # owner: Y
cheat = st.Page("app_pages/cheatsheet.py", title="My cheat sheet", icon=":material/checklist:")
nav = st.navigation([home, ballot, cheat, decoded, ask, how], position="top")
from i18n import switcher  # owner: Z; one language choice for every page
switcher()
nav.run()
