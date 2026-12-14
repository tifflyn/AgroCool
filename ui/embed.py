"""HTML embedding helper that survives the st.components.v1.html -> st.iframe migration."""

from __future__ import annotations

import streamlit as st
import streamlit.components.v1 as components


def embed_html(html: str, height: int) -> None:
    """Embed a self-contained HTML document (scripts allowed, same-origin) in the page."""
    if hasattr(st, "iframe"):
        st.iframe(html, height=height)
    else:  # older Streamlit releases
        components.html(html, height=height, scrolling=False)
