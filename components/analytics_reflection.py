"""Analytics & Hindsight Reflection view identifying recurring patterns and insights."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.database import SupportDatabase
from src.memory_service import HindsightMemoryService, HindsightServiceError, ReflectionBundle

from .ui_helpers import render_memory_card


def render_analytics_reflection(
    db: SupportDatabase,
    memory_service: HindsightMemoryService,
    customer: dict[str, Any],
    hs_ok: bool,
) -> None:
    """Render CRM analytics alongside Hindsight reflect() pattern synthesis."""
    st.subheader(f"Analytics & Hindsight Reflection — {customer['name']}")

    # --- Section 1: Support & Memory Analytics (SQLite CRM metrics) ---
    scope_all = st.toggle("Show workspace-wide CRM analytics (all customers)", value=True)
    analytics = db.get_ticket_analytics(customer_id=None if scope_all else customer["id"])

    a1, a2, a3, a4 = st.columns(4)
    total_tickets = sum(analytics["by_status"].values())
    resolved_tickets = analytics["by_status"].get("resolved", 0)
    a1.metric("Total Tickets", total_tickets)
    a2.metric("Resolved Tickets", resolved_tickets)
    a3.metric("Total Memory Recalls", analytics["total_recalled"])
    a4.metric("Retained Support Turns", analytics["total_retained_turns"])

    c_left, c_right = st.columns(2, gap="large")
    with c_left:
        st.markdown("**Tickets by Category**")
        if analytics["by_category"]:
            st.bar_chart(analytics["by_category"])
        else:
            st.caption("No ticket categories recorded yet.")
    with c_right:
        st.markdown("**Tickets by Status**")
        if analytics["by_status"]:
            st.bar_chart(analytics["by_status"])
        else:
            st.caption("No ticket statuses recorded yet.")

    st.divider()

    # --- Section 2: Hindsight Reflect Pattern Synthesis ---
    st.markdown(f"### 🔮 Hindsight Pattern Reflection (`{customer['hindsight_bank_id']}`)")
    st.caption(
        "Hindsight `reflect()` reasons over accumulated world facts, experiences, and "
        "consolidated observations to surface recurring issues, preferences, proven fixes, "
        "and recommendations for future support."
    )

    if not hs_ok:
        st.error("Connect the Hindsight server to run live `reflect()` pattern analysis.")
        return

    pattern_queries = {
        "Frequently Reported Issues": (
            f"Identify the most frequently reported issues, recurring errors, and root causes "
            f"for {customer['name']} ({customer.get('company') or 'this customer'})."
        ),
        "Common Customer Preferences": (
            f"Identify {customer['name']}'s common communication preferences, workflow constraints, "
            f"timezone/channel preferences, and technical environment details."
        ),
        "Previously Successful Resolutions": (
            f"Summarize all previously successful resolutions and proven workarounds for "
            f"{customer['name']}, plus any approaches that failed or should be avoided."
        ),
        "Future Support Recommendations": (
            f"Based on {customer['name']}'s accumulated support history, provide actionable "
            f"recommendations for future support interactions and proactive risk prevention."
        ),
    }

    if st.button("✨ Run Full 4-Pattern Hindsight Reflection", type="primary"):
        results: dict[str, ReflectionBundle] = {}
        try:
            with st.spinner("Running Hindsight reflect() across all 4 support pattern dimensions..."):
                for title, q in pattern_queries.items():
                    results[title] = memory_service.reflect_insights(
                        customer=customer,
                        query=q,
                        budget="mid",
                        include_facts=True,
                    )
            st.session_state["pattern_reflections"] = {
                "bank_id": customer["hindsight_bank_id"],
                "results": results,
            }
        except HindsightServiceError as exc:
            st.error(str(exc))

    cached_patterns = st.session_state.get("pattern_reflections", {})
    if cached_patterns.get("bank_id") == customer["hindsight_bank_id"] and cached_patterns.get("results"):
        results_map: dict[str, ReflectionBundle] = cached_patterns["results"]
        p_cols = st.columns(2, gap="medium")
        for idx, (title, bundle) in enumerate(results_map.items()):
            with p_cols[idx % 2]:
                with st.container(border=True):
                    st.markdown(f"#### {title}")
                    st.markdown(bundle.text or "_No reflection text returned yet._")
                    if bundle.evidence_memories:
                        st.caption(f"Grounded in {len(bundle.evidence_memories)} Hindsight fact(s)")

    st.markdown("#### Custom Reflection Query")
    with st.form("custom_reflect_form"):
        custom_q = st.text_input(
            "Ask Hindsight Reflect anything about this customer",
            value=pattern_queries["Future Support Recommendations"],
        )
        budget = st.selectbox("Reflection Budget", ["low", "mid", "high"], index=1)
        run_custom = st.form_submit_button("Generate Hindsight Reflection")

    if run_custom and custom_q.strip():
        try:
            with st.spinner("Running Hindsight reflect() over customer memory bank..."):
                res = memory_service.reflect_insights(
                    customer=customer,
                    query=custom_q,
                    budget=budget,
                    include_facts=True,
                )
                st.session_state["last_insight_result"] = res
        except HindsightServiceError as exc:
            st.error(str(exc))

    insight: ReflectionBundle | None = st.session_state.get("last_insight_result")
    if insight and insight.bank_id == customer["hindsight_bank_id"]:
        with st.container(border=True):
            st.markdown(f"**Query:** _{insight.query}_")
            st.markdown(insight.text)

        if insight.mental_models:
            with st.expander(f"Mental Models Used ({len(insight.mental_models)})"):
                for mm in insight.mental_models:
                    st.markdown(f"- {mm}")

        if insight.evidence_memories:
            with st.expander(
                f"Supporting Hindsight Facts Cited ({len(insight.evidence_memories)})",
                expanded=True,
            ):
                for ev in insight.evidence_memories:
                    render_memory_card(
                        text=ev["text"],
                        memory_type=ev["type"],
                        context=ev.get("context"),
                        tags=ev.get("tags"),
                    )
