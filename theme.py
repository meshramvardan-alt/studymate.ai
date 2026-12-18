"""The dark-purple / indigo look of StudyMate AI.

Streamlit's own colours are set in .streamlit/config.toml. This file adds
extra CSS for cards, the banner at the top of each page and the sidebar.
"""

from __future__ import annotations

import streamlit as st

CSS = """
<style>
:root {
  --sm-primary: #8b5cf6;
  --sm-indigo: #6366f1;
  --sm-card: #1e1750;
  --sm-border: #3b3180;
  --sm-muted: #b4aee0;
}

.block-container { padding-top: 4.2rem; padding-bottom: 4rem; max-width: 1200px; }

/* Banner at the top of every page */
.sm-hero {
  background: linear-gradient(135deg, #4c1d95 0%, #4338ca 55%, #6d28d9 100%);
  border-radius: 18px; padding: 1.4rem 1.7rem; margin-bottom: 1.3rem;
  box-shadow: 0 10px 30px rgba(76, 29, 149, 0.35);
}
.sm-hero h1 { margin: 0; padding: 0; font-size: 1.9rem; color: #ffffff; line-height: 1.25; }
.sm-hero p  { margin: 0.35rem 0 0 0; color: #ddd6fe; font-size: 1rem; }

/* Small number cards on the dashboard */
.sm-metric {
  background: var(--sm-card); border: 1px solid var(--sm-border);
  border-radius: 14px; padding: 1rem 1.15rem; height: 100%;
}
.sm-metric .label { color: var(--sm-muted); font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.07em; }
.sm-metric .value { color: #ffffff; font-size: 1.9rem; font-weight: 700; line-height: 1.25; }
.sm-metric .hint  { color: var(--sm-muted); font-size: 0.82rem; }

/* Little coloured labels */
.sm-badge { display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px; font-size: 0.75rem; font-weight: 600; }
.sm-badge.ok   { background: rgba(34, 197, 94, 0.18);  color: #86efac; }
.sm-badge.warn { background: rgba(245, 158, 11, 0.18); color: #fcd34d; }
.sm-badge.bad  { background: rgba(239, 68, 68, 0.18);  color: #fca5a5; }

/* Sidebar */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #1a1440 0%, #120d33 100%);
  border-right: 1px solid #2e2670;
}
.sm-brand { font-size: 1.45rem; font-weight: 800; color: #ffffff; margin-bottom: 0.1rem; }
.sm-brand span { color: #a78bfa; }
.sm-tagline { color: var(--sm-muted); font-size: 0.82rem; margin-bottom: 0.9rem; }
section[data-testid="stSidebar"] [role="radiogroup"] > label {
  padding: 0.5rem 0.8rem; border-radius: 10px; margin-bottom: 0.2rem; transition: background 0.15s;
}
section[data-testid="stSidebar"] [role="radiogroup"] > label:hover { background: rgba(139, 92, 246, 0.16); }
section[data-testid="stSidebar"] [role="radiogroup"] > label:has(input:checked) {
  background: linear-gradient(90deg, rgba(139, 92, 246, 0.45), rgba(99, 102, 241, 0.25));
}

/* Buttons, tabs, expanders */
.stButton > button, .stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {
  border-radius: 10px; font-weight: 600;
}
div[data-testid="stExpander"] { border-radius: 12px; border: 1px solid var(--sm-border); }
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }

/* Phones and small tablets */
@media (max-width: 768px) {
  .block-container { padding: 3.6rem 0.8rem 3rem 0.8rem; }
  .sm-hero { padding: 1rem 1.1rem; border-radius: 14px; }
  .sm-hero h1 { font-size: 1.4rem; }
  .sm-metric .value { font-size: 1.5rem; }
}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
