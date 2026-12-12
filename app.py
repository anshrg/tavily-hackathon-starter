"""Austin Ballot Decoder: entry point (owner: C).

Run: uv run streamlit run app.py
"""

import streamlit as st

st.set_page_config(page_title="Austin Ballot Decoder", page_icon=":material/how_to_vote:", layout="wide")

home = st.Page("app_pages/home.py", title="Home", icon=":material/home:", default=True)
ballot = st.Page("app_pages/ballot.py", title="Your ballot", icon=":material/how_to_vote:")
ask = st.Page("app_pages/ask.py", title="Ask your ballot", icon=":material/forum:")  # owner: X
st.navigation([home, ballot, ask], position="top").run()
