"""How it works: the Tavily + Claude pipeline, with live totals from the saved pipeline records."""

from collections import Counter

import pandas as pd
import streamlit as st

from provenance_ui import domain, pipeline_stats, source_kind

st.title("How it works")
st.markdown("Every record on this site is built by the same four steps. The numbers below are counted from the "
            "pipeline's own saved records, not written by hand.")

stats = pipeline_stats()
props, cands = stats["props"], stats["cands"]
rows = props + cands

# ---------- headline totals ----------
m = st.columns(5)
m[0].metric("Tavily searches", sum(r["Tavily searches"] for r in rows), border=True)
m[1].metric("Tavily extracts", sum(r["Tavily extracts"] for r in rows), border=True,
            help="Full-page or passage extraction from long official documents and campaign sites.")
m[2].metric("Quotes verified", sum(r["Quotes verified"] for r in rows), border=True,
            help="Every quote was found word for word on the page Tavily fetched.")
m[3].metric("Quotes dropped", sum(r.get("Quotes dropped", 0) for r in props), border=True,
            help="Quotes Claude proposed that were not on the page. They are thrown out, never shown.")
m[4].metric("Fact-check edits", sum(r.get("Fact-check edits", 0) for r in props), border=True,
            help="Fields a second Claude pass trimmed because their quotes didn't fully back them up.")

# ---------- the pipeline ----------
st.subheader("The pipeline", icon=":material/account_tree:")
STEPS = [
    (":material/search:", "1 · Find", "Tavily **search**",
     "Advanced search, limited to official City and County sites and a fixed list of local newsrooms. "
     "Every candidate gets the same queries and the same source list."),
    (":material/article:", "2 · Read", "Tavily **extract**",
     "Pulls the passages about one proposition out of long official election orders, and reads candidates' "
     "own campaign sites."),
    (":material/auto_awesome:", "3 · Explain", "Claude",
     "Writes plain English using **only** the numbered pages, and must quote them word for word. "
     "If no page says it, the answer is \"not found\"."),
    (":material/fact_check:", "4 · Verify", "Our code + Claude",
     "Code checks each quote against the fetched page and drops misses. A second Claude pass removes any "
     "sentence its quotes don't support."),
]
cols = st.columns(4)
for col, (icon, title, who, body) in zip(cols, STEPS):
    with col.container(border=True, height="stretch"):
        st.markdown(f"### {icon} {title}")
        st.markdown(f":orange-badge[{who}]")
        st.markdown(body)

# ---------- where the facts come from ----------
st.subheader("Where the cited facts come from", icon=":material/source:")
urls = [u for r in rows for u in r["_urls"]]
kinds = Counter(source_kind(u) for u in urls)
tiles = [(":material/account_balance: Official City & County sources", kinds["official"]),
         (":material/newspaper: Local news", kinds["news"])] + ([(":material/language: Other web (e.g. campaign sites)",
                                                                   kinds["web"])] if kinds["web"] else [])
for col, (label, n) in zip(st.columns(len(tiles)), tiles):
    col.metric(label, n, border=True)
by_domain = Counter(domain(u) for u in urls)
st.dataframe(
    pd.DataFrame([{"Site": d, "Type": {"official": "Official", "news": "Local news", "web": "Web"}[source_kind("https://" + d)],
                   "Times used": n} for d, n in by_domain.most_common()]),
    hide_index=True, width="stretch",
)
st.caption("Propositions: pages Claude read. Candidates: pages behind each verified quote.")

# ---------- per record ----------
st.subheader("Every record, step by step", icon=":material/table_rows:")
if props:
    st.markdown("**Propositions**")
    st.dataframe(pd.DataFrame(props).drop(columns="_urls"), hide_index=True, width="stretch")
if cands:
    st.markdown("**Candidates**")
    st.dataframe(pd.DataFrame(cands).drop(columns="_urls"), hide_index=True, width="stretch")
st.caption("Open any proposition on the ballot page and expand **How we decoded this** to see every search, "
           "every page, and every quote that was kept or dropped.")
