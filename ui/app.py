"""Legacy Streamlit entrypoint.

The primary PlateMind UI is the dark-theme HTML app at ``ui/index.html``,
served by FastAPI at ``/``:

    uvicorn restaurant_rec.api.app:app --reload --port 8000
    # open http://127.0.0.1:8000/

This module remains only for optional Streamlit demos.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="PlateMind", layout="centered")
st.title("PlateMind moved")
st.markdown(
    """
The recommendation UI now uses the **PlateMind** dark-theme design.

1. Start the API from the repo root:
   ```bash
   uvicorn restaurant_rec.api.app:app --reload --port 8000
   ```
2. Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/)

Design source: `stitch_platemind_ai_dining_interface/`.
"""
)
