"""Shared Streamlit styling, memory card rendering, and session state helpers."""

from __future__ import annotations

import html
from datetime import datetime, timezone
from typing import Any

import streamlit as st

from src.memory_service import RetainSummary

CUSTOM_CSS = """
<style>
    .hero-banner {
        border: 1px solid rgba(99, 102, 241, 0.28);
        border-radius: 12px;
        padding: 1rem 1.25rem;
        margin-bottom: 1rem;
        background: linear-gradient(135deg, rgba(99, 102, 241, 0.10), rgba(14, 165, 233, 0.06));
    }
    .hero-title {
        font-size: 1.55rem;
        font-weight: 700;
        margin: 0 0 0.25rem 0;
    }
    .hero-subtitle {
        font-size: 0.94rem;
        opacity: 0.85;
        margin: 0;
    }
    .memory-card {
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-left: 4px solid #6366f1;
        border-radius: 8px;
        padding: 0.75rem 0.9rem;
        margin-bottom: 0.6rem;
        background-color: rgba(99, 102, 241, 0.05);
    }
    .memory-badge {
        display: inline-block;
        padding: 0.12rem 0.5rem;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-right: 0.35rem;
    }
    .badge-world { background: #dbeafe; color: #1e40af; }
    .badge-experience { background: #dcfce7; color: #166534; }
    .badge-observation { background: #fef3c7; color: #92400e; }
    .badge-default { background: #e5e7eb; color: #374151; }
    .privacy-pill {
        display: inline-block;
        padding: 0.15rem 0.55rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        background: rgba(16, 185, 129, 0.14);
        color: #047857;
        border: 1px solid rgba(16, 185, 129, 0.35);
    }
</style>
"""


def inject_css() -> None:
    """Inject global CSS styles into the Streamlit page."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_page_header(customer: dict[str, Any] | None = None) -> None:
    """Render project title, description, and active customer isolation badge."""
    cust_html = ""
    if customer:
        safe_name = html.escape(str(customer["name"]))
        safe_code = html.escape(str(customer["customer_code"]))
        safe_bank = html.escape(str(customer["hindsight_bank_id"]))
        cust_html = (
            f"<div style='margin-top:0.55rem;font-size:0.84rem;'>"
            f"Active Customer: <strong>{safe_name}</strong> (<code>{safe_code}</code>) &nbsp;|&nbsp; "
            f"<span class='privacy-pill'>Isolated Bank: {safe_bank}</span>"
            f"</div>"
        )

    st.markdown(
        f"""
        <div class="hero-banner">
            <div class="hero-title">🧠 SupportMind AI — Persistent Memory Customer Support Agent</div>
            <p class="hero-subtitle">
                AI support assistant powered by <strong>Hindsight by Vectorize</strong> (Retain, Recall, Reflect),
                <strong>Groq LLM</strong>, and <strong>SQLite CRM</strong> — remembering customer issues,
                preferences, and proven resolutions across sessions.
            </p>
            {cust_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _badge_class(memory_type: str) -> str:
    mt = (memory_type or "").lower()
    if mt == "world":
        return "badge-world"
    if mt == "experience":
        return "badge-experience"
    if mt == "observation":
        return "badge-observation"
    return "badge-default"


def render_memory_card(
    text: str,
    memory_type: str = "world",
    context: str | None = None,
    tags: list[str] | None = None,
    timestamp: str | None = None,
) -> None:
    """Render a styled Hindsight memory card."""
    badge_cls = _badge_class(memory_type)
    safe_type = html.escape(memory_type)
    safe_text = html.escape(text)
    tags_html = ""
    if tags:
        tags_html = " ".join(f"<code>#{html.escape(str(t))}</code>" for t in tags[:5])
    meta_parts = []
    if context:
        meta_parts.append(f"Context: {html.escape(str(context))}")
    if timestamp:
        meta_parts.append(f"Time: {html.escape(str(timestamp))}")
    meta_line = " • ".join(meta_parts)

    st.markdown(
        f"""
        <div class="memory-card">
            <div>
                <span class="memory-badge {badge_cls}">{safe_type}</span>
                {tags_html}
            </div>
            <div style="margin-top: 0.4rem; font-size: 0.92rem;">{safe_text}</div>
            {f'<div style="margin-top: 0.3rem; font-size: 0.76rem; opacity: 0.75;">{meta_line}</div>' if meta_line else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


def init_session_state() -> None:
    """Initialize expected session state keys safely."""
    defaults: dict[str, Any] = {
        "nav_page": "💬 Customer Support Chat",
        "last_recall": None,
        "last_reflection": None,
        "last_retain": None,
        "last_insight_result": None,
        "pattern_reflections": {},
        "recall_explorer_result": None,
        "dashboard_snapshot": {},
        "retention_activity": [],
        "draft_resolution": "",
        "demo_step1": None,
        "demo_step2": None,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def record_retention_activity(summary: RetainSummary, label: str) -> None:
    """Append a real Hindsight retain() event to the session activity log."""
    activity: list[dict[str, Any]] = st.session_state.get("retention_activity", [])
    activity.insert(
        0,
        {
            "timestamp": summary.timestamp or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "bank_id": summary.bank_id,
            "label": label,
            "items_count": summary.items_count,
            "operation_id": summary.operation_id or "sync",
            "context": summary.context or "",
            "redacted": summary.redacted_categories,
        },
    )
    st.session_state["retention_activity"] = activity[:30]


def reset_ui_memory_state() -> None:
    """Clear cached memory traces from session state (e.g., on customer switch or reset)."""
    st.session_state["last_recall"] = None
    st.session_state["last_reflection"] = None
    st.session_state["last_retain"] = None
    st.session_state["last_insight_result"] = None
    st.session_state["pattern_reflections"] = {}
    st.session_state["recall_explorer_result"] = None
    st.session_state["dashboard_snapshot"] = {}
    st.session_state["draft_resolution"] = ""
