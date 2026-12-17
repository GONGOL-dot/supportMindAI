"""Persistent Memory Dashboard displaying isolated Hindsight customer memory."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.database import SupportDatabase
from src.memory_service import HindsightMemoryService, HindsightServiceError, RecallBundle

from .ui_helpers import record_retention_activity, render_memory_card


def render_memory_dashboard(
    db: SupportDatabase,
    memory_service: HindsightMemoryService,
    customer: dict[str, Any],
    hs_ok: bool,
) -> None:
    """Display Customer ID, issues, preferences, past resolutions, recalled memories, and retain log."""
    st.subheader(f"Persistent Memory Dashboard — {customer['name']}")

    tickets = db.list_tickets(customer_id=customer["id"])
    bank_id = customer["hindsight_bank_id"]

    # Top Customer ID & Bank Isolation Cards
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Customer ID", customer["customer_code"])
    m2.metric("Plan Tier", customer.get("plan_tier") or "Pro")
    m3.metric("Support Tickets", len(tickets))
    m4.metric("Memory Scope", "Isolated Bank")
    st.caption(
        f"Hindsight Bank ID: `{bank_id}` • Company: **{customer.get('company') or 'N/A'}** • "
        "Strict customer memory isolation enforced."
    )

    if not hs_ok:
        st.error("Connect Hindsight server to load persistent memories from Hindsight.")
        return

    # Fetch real stored memories + targeted Hindsight recall views
    load_btn = st.button("🔄 Refresh Persistent Memory Snapshot from Hindsight", type="primary")
    snapshot_cache: dict[str, Any] = st.session_state.get("dashboard_snapshot", {})
    if load_btn or snapshot_cache.get("bank_id") != bank_id:
        try:
            with st.spinner("Loading persistent memories from Hindsight bank..."):
                stored_memories = memory_service.list_bank_memories(customer=customer, limit=40)
                pref_recall = memory_service.recall_memories(
                    customer=customer,
                    query=f"What are {customer['name']}'s communication preferences, constraints, and technical environment?",
                    budget="low",
                )
                issues_recall = memory_service.recall_memories(
                    customer=customer,
                    query=f"What issues, errors, or failures has {customer['name']} reported?",
                    budget="low",
                )
                res_recall = memory_service.recall_memories(
                    customer=customer,
                    query=f"What successful solutions, fixes, and resolutions worked for {customer['name']}?",
                    budget="low",
                )
                snapshot_cache = {
                    "bank_id": bank_id,
                    "stored_memories": stored_memories,
                    "pref_recall": pref_recall,
                    "issues_recall": issues_recall,
                    "res_recall": res_recall,
                }
                st.session_state["dashboard_snapshot"] = snapshot_cache
        except HindsightServiceError as exc:
            st.error(str(exc))
            return

    stored_memories: list[dict[str, Any]] = snapshot_cache.get("stored_memories", [])
    pref_recall: RecallBundle | None = snapshot_cache.get("pref_recall")
    issues_recall: RecallBundle | None = snapshot_cache.get("issues_recall")
    res_recall: RecallBundle | None = snapshot_cache.get("res_recall")

    # 3-Column Persistent Memory Overview: Issues | Preferences | Past Resolutions
    col_issues, col_prefs, col_res = st.columns(3, gap="medium")

    with col_issues:
        st.markdown("#### 🚨 Previously Reported Issues")
        if issues_recall and issues_recall.items:
            for item in issues_recall.items[:5]:
                render_memory_card(
                    text=item.text,
                    memory_type=item.memory_type,
                    context=item.context,
                    tags=item.tags,
                    timestamp=item.occurred_start or item.mentioned_at,
                )
        elif tickets:
            st.caption("No Hindsight issue memories yet. SQLite tickets for this customer:")
            for t in tickets[:4]:
                st.markdown(f"- **{t['ticket_code']}**: {t['subject']} (`{t['status']}`)")
        else:
            st.info("No reported issues in Hindsight yet.")

    with col_prefs:
        st.markdown("#### ⚙️ Customer Preferences")
        if pref_recall and pref_recall.items:
            for item in pref_recall.items[:5]:
                render_memory_card(
                    text=item.text,
                    memory_type=item.memory_type,
                    context=item.context,
                    tags=item.tags,
                    timestamp=item.occurred_start or item.mentioned_at,
                )
        else:
            st.info("No preference memories stored in Hindsight yet.")

    with col_res:
        st.markdown("#### ✅ Past Resolutions")
        if res_recall and res_recall.items:
            for item in res_recall.items[:5]:
                render_memory_card(
                    text=item.text,
                    memory_type=item.memory_type,
                    context=item.context,
                    tags=item.tags,
                    timestamp=item.occurred_start or item.mentioned_at,
                )
        else:
            st.info("No past resolution memories stored in Hindsight yet.")

    st.divider()

    # Interactive Recall & Relevant Recalled Memories | Memory Retention Activity
    col_left, col_right = st.columns([1.15, 1.0], gap="large")

    with col_left:
        st.markdown("#### 🔍 Relevant Recalled Memories (`client.recall`)")
        with st.form("recall_tester_form"):
            rq = st.text_input(
                "Query Hindsight Memory",
                placeholder="How did we resolve payment or webhook failures?",
            )
            r_types = st.multiselect(
                "Fact Types Filter (optional)",
                options=["world", "experience", "observation"],
                default=[],
            )
            r_budget = st.selectbox("Recall Budget", ["low", "mid", "high"], index=1)
            run_recall = st.form_submit_button("Recall Memories", type="primary")

        if run_recall and rq.strip():
            try:
                with st.spinner("Searching Hindsight multi-strategy index (TEMPR)..."):
                    bundle = memory_service.recall_memories(
                        customer=customer,
                        query=rq,
                        types=r_types or None,
                        budget=r_budget,
                    )
                    st.session_state["recall_explorer_result"] = bundle
            except HindsightServiceError as exc:
                st.error(str(exc))

        explored: RecallBundle | None = st.session_state.get("recall_explorer_result")
        active_recall = (
            explored
            if explored and explored.bank_id == bank_id
            else st.session_state.get("last_recall")
        )
        if active_recall and active_recall.bank_id == bank_id:
            st.caption(
                f"Showing **{len(active_recall.items)}** recalled memories for query: _{active_recall.query}_"
            )
            for item in active_recall.items:
                render_memory_card(
                    text=item.text,
                    memory_type=item.memory_type,
                    context=item.context,
                    tags=item.tags,
                    timestamp=item.occurred_start or item.mentioned_at,
                )
            if active_recall.entity_summaries:
                with st.expander("Resolved Entity Observations"):
                    for name, obs in active_recall.entity_summaries.items():
                        st.markdown(f"**{name}:** {obs}")
        else:
            st.caption("Run a recall query above or send a chat message to inspect recalled memories.")

    with col_right:
        st.markdown("#### 📝 Memory Retention Activity (`client.retain`)")
        with st.form("manual_retain_form", clear_on_submit=True):
            fact_text = st.text_area(
                "Retain New Customer Fact, Preference, or Resolution",
                placeholder="Customer prefers async email updates and uses Stripe webhooks behind Cloudflare.",
                height=90,
            )
            fact_ctx = st.text_input("Context", value="Agent onboarding / profile note")
            fact_tags = st.text_input("Tags (comma-separated)", value="preferences, tech-stack")
            retain_btn = st.form_submit_button("Retain to Hindsight")

        if retain_btn:
            if not fact_text.strip():
                st.error("Enter memory content to retain.")
            else:
                tags = [t.strip() for t in fact_tags.split(",") if t.strip()]
                try:
                    with st.spinner("Retaining memory unit into Hindsight..."):
                        res = memory_service.retain_fact(
                            customer=customer,
                            content=fact_text,
                            context=fact_ctx,
                            tags=tags or None,
                        )
                    record_retention_activity(res, label="Manual agent retain")
                    st.session_state["dashboard_snapshot"] = {}
                    if res.redacted_categories:
                        st.warning(
                            f"Redacted sensitive fields ({', '.join(res.redacted_categories)}) before retaining."
                        )
                    st.success(f"Retained {res.items_count} item(s) into `{res.bank_id}`.")
                    st.rerun()
                except HindsightServiceError as exc:
                    st.error(str(exc))

        # Session retention activity + Hindsight stored memory units
        activity = [
            ev for ev in st.session_state.get("retention_activity", []) if ev.get("bank_id") == bank_id
        ]
        if activity:
            st.markdown("**Recent Retention Activity (This Session)**")
            for ev in activity[:6]:
                st.caption(
                    f"• `{ev['timestamp']}` — **{ev['label']}** "
                    f"({ev['items_count']} item(s), op: `{ev['operation_id']}`)"
                )

        st.markdown(f"**Stored Memory Units in Hindsight (`{len(stored_memories)}` loaded)**")
        if stored_memories:
            for mem in stored_memories[:12]:
                render_memory_card(
                    text=mem["text"],
                    memory_type=mem["type"],
                    context=mem.get("context"),
                    tags=mem.get("tags"),
                    timestamp=mem.get("occurred_start") or mem.get("mentioned_at"),
                )
        else:
            st.info(
                "This customer's Hindsight bank is currently empty. Seed starter history or send a chat message."
            )
