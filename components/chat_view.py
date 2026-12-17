"""Customer Support Chat view with live Hindsight Recall, Reflect, Groq, and Retain."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.config import AppConfig
from src.database import SupportDatabase
from src.llm_service import GroqServiceError, GroqSupportAgent
from src.memory_service import (
    HindsightMemoryService,
    HindsightServiceError,
    RecallBundle,
    ReflectionBundle,
    RetainSummary,
)
from src.safety import sanitize_sensitive_data

from .ui_helpers import record_retention_activity, render_memory_card


def render_chat_view(
    config: AppConfig,
    db: SupportDatabase,
    memory_service: HindsightMemoryService,
    customer: dict[str, Any],
    selected_model: str,
    use_reflect_in_chat: bool,
    recall_budget: str,
    hs_ok: bool,
) -> None:
    """Live support conversation with real Hindsight Recall -> Groq -> Hindsight Retain."""
    tickets = db.list_tickets(customer_id=customer["id"])

    col_ticket_sel, col_new_ticket = st.columns([2.2, 1])
    with col_new_ticket:
        with st.popover("🎫 New Support Ticket", use_container_width=True):
            with st.form("create_ticket_form", clear_on_submit=True):
                subj = st.text_input(
                    "Subject",
                    placeholder="Webhook HMAC errors after deploying new worker",
                )
                cat = st.selectbox(
                    "Category",
                    ["Technical", "API & Webhooks", "Authentication", "Billing", "Compliance"],
                )
                prio = st.selectbox("Priority", ["Low", "Medium", "High", "Urgent"], index=1)
                if st.form_submit_button("Open Ticket", use_container_width=True):
                    if not subj.strip():
                        st.error("Ticket subject is required.")
                    else:
                        new_t = db.create_ticket(
                            customer_id=customer["id"],
                            subject=subj,
                            category=cat,
                            priority=prio,
                        )
                        st.session_state["selected_ticket_id"] = new_t["id"]
                        st.rerun()

    if not tickets:
        st.info(
            f"No tickets yet for **{customer['name']}**. Click **New Support Ticket** to start a conversation."
        )
        return

    with col_ticket_sel:
        ticket_labels = [
            f"[{t['status'].upper()}] {t['ticket_code']} — {t['subject']} ({t['category']})"
            for t in tickets
        ]
        default_idx = 0
        saved_tid = st.session_state.get("selected_ticket_id")
        if saved_tid is not None:
            for i, t in enumerate(tickets):
                if t["id"] == saved_tid:
                    default_idx = i
                    break
        t_idx = st.selectbox(
            "Select Active Ticket",
            range(len(tickets)),
            index=default_idx,
            format_func=lambda i: ticket_labels[i],
        )
        active_ticket = tickets[t_idx]
        st.session_state["selected_ticket_id"] = active_ticket["id"]

    st.caption(
        f"Ticket **{active_ticket['ticket_code']}** • Category: **{active_ticket['category']}** • "
        f"Priority: **{active_ticket['priority']}** • Status: **{active_ticket['status'].upper()}** • "
        f"Isolated Bank: `{customer['hindsight_bank_id']}`"
    )

    chat_col, trace_col = st.columns([1.65, 1.0], gap="large")

    with chat_col:
        messages = db.get_messages(active_ticket["id"])
        chat_box = st.container(height=420, border=True)
        with chat_box:
            if not messages:
                st.caption(
                    "Send a customer message below. SupportMind AI will recall relevant history from "
                    "Hindsight, reply via Groq, and retain new facts back to Hindsight."
                )
            for msg in messages:
                avatar = "👤" if msg["role"] == "customer" else "🧠"
                with st.chat_message("user" if msg["role"] == "customer" else "assistant", avatar=avatar):
                    st.markdown(msg["content"])
                    if msg["role"] == "assistant":
                        badges = []
                        if msg.get("recalled_count"):
                            badges.append(f"Recalled {msg['recalled_count']} memories")
                        if msg.get("retained_to_hindsight"):
                            badges.append("Retained to Hindsight")
                        if badges:
                            st.caption(" • ".join(badges))

        user_prompt = st.chat_input(
            f"Message as {customer['name']}...",
            key=f"chat_input_{active_ticket['id']}",
        )

        if user_prompt:
            if not hs_ok:
                st.error(
                    "Cannot process turn: Hindsight server is unreachable. Start Hindsight first "
                    "(real Hindsight integration is required)."
                )
            elif not config.has_groq_key:
                st.error("Missing GROQ_API_KEY in .env.")
            else:
                sanitized = sanitize_sensitive_data(user_prompt)
                safe_prompt = sanitized.sanitized_text
                if sanitized.had_redactions:
                    st.warning(
                        f"Privacy Guard redacted sensitive data ({', '.join(sanitized.redacted_categories)}) "
                        "before saving or retaining."
                    )

                db.add_message(active_ticket["id"], role="customer", content=safe_prompt)
                db.touch_customer(customer["id"])

                try:
                    with st.spinner("1/3 Recalling persistent customer memories from Hindsight..."):
                        recall_query = f"{active_ticket['subject']}. {safe_prompt}"
                        recall_bundle: RecallBundle = memory_service.recall_memories(
                            customer=customer,
                            query=recall_query,
                            budget=recall_budget,
                        )
                        st.session_state["last_recall"] = recall_bundle

                    reflection_bundle: ReflectionBundle | None = None
                    if use_reflect_in_chat:
                        with st.spinner("2/3 Reflecting on customer history in Hindsight..."):
                            reflect_query = (
                                f"Based on past history and preferences for {customer['name']}, "
                                f"what context or proven solutions apply to: {safe_prompt}"
                            )
                            reflection_bundle = memory_service.reflect_insights(
                                customer=customer,
                                query=reflect_query,
                                budget="low",
                            )
                            st.session_state["last_reflection"] = reflection_bundle
                    else:
                        st.session_state["last_reflection"] = None

                    with st.spinner("Generating personalized response with Groq..."):
                        agent = GroqSupportAgent(
                            api_key=config.groq_api_key,
                            model=selected_model,
                        )
                        history_before = db.get_messages(active_ticket["id"])
                        reply = agent.generate_reply(
                            customer=customer,
                            ticket=active_ticket,
                            conversation_history=history_before,
                            user_message=safe_prompt,
                            recall_bundle=recall_bundle,
                            reflection_bundle=reflection_bundle,
                        )

                    with st.spinner("3/3 Retaining conversation facts in Hindsight..."):
                        retain_res: RetainSummary = memory_service.retain_interaction(
                            customer=customer,
                            ticket=active_ticket,
                            customer_message=safe_prompt,
                            assistant_response=reply.content,
                        )
                        st.session_state["last_retain"] = retain_res
                        record_retention_activity(
                            retain_res,
                            label=f"Chat turn on {active_ticket['ticket_code']}",
                        )

                    db.add_message(
                        active_ticket["id"],
                        role="assistant",
                        content=reply.content,
                        recalled_count=len(recall_bundle.items),
                        retained_to_hindsight=retain_res.success,
                    )
                    if active_ticket["status"] == "open":
                        db.update_ticket_status(active_ticket["id"], "in_progress")
                    st.rerun()

                except (HindsightServiceError, GroqServiceError) as exc:
                    st.error(str(exc))

        # --- Ticket Resolution & Solution Retention ---
        with st.expander("✅ Resolve / Update Ticket & Retain Solution to Hindsight"):
            r_col1, r_col2 = st.columns([1, 1])
            with r_col1:
                status_options = ["open", "in_progress", "resolved", "escalated"]
                cur_idx = (
                    status_options.index(active_ticket["status"])
                    if active_ticket["status"] in status_options
                    else 0
                )
                new_status = st.selectbox("Ticket Status", status_options, index=cur_idx)
            with r_col2:
                if st.button("✨ Auto-Draft Summary (Groq)", use_container_width=True):
                    if not config.has_groq_key:
                        st.error("Missing GROQ_API_KEY in .env.")
                    else:
                        try:
                            with st.spinner("Drafting concise resolution summary with Groq..."):
                                agent = GroqSupportAgent(
                                    api_key=config.groq_api_key,
                                    model=selected_model,
                                )
                                st.session_state["draft_resolution"] = agent.draft_resolution_summary(
                                    active_ticket,
                                    db.get_messages(active_ticket["id"]),
                                )
                        except GroqServiceError as exc:
                            st.error(str(exc))

            default_res_text = (
                st.session_state.get("draft_resolution")
                or active_ticket.get("resolution_summary")
                or ""
            )
            res_summary = st.text_area(
                "Resolution Summary / Successful Solution",
                value=default_res_text,
                placeholder="Describe the root cause and fix that worked so Hindsight remembers it.",
                height=100,
            )
            if st.button("Save Status & Retain Solution in Hindsight", type="primary"):
                safe_summary = sanitize_sensitive_data(res_summary).sanitized_text
                db.update_ticket_status(active_ticket["id"], new_status, safe_summary)
                st.session_state["draft_resolution"] = ""
                if safe_summary.strip() and hs_ok:
                    try:
                        with st.spinner("Retaining verified resolution into Hindsight..."):
                            summary = memory_service.retain_ticket_resolution(
                                customer=customer,
                                ticket=active_ticket,
                                resolution_summary=safe_summary,
                            )
                        st.session_state["last_retain"] = summary
                        record_retention_activity(
                            summary,
                            label=f"Resolution stored for {active_ticket['ticket_code']}",
                        )
                        st.success(
                            f"Updated ticket to '{new_status}' and retained solution in Hindsight."
                        )
                    except HindsightServiceError as exc:
                        st.warning(f"SQLite updated, but Hindsight retain failed: {exc}")
                else:
                    st.success(f"Updated ticket status to '{new_status}'.")
                st.rerun()

    with trace_col:
        st.subheader("Live Hindsight Memory Trace")
        last_recall: RecallBundle | None = st.session_state.get("last_recall")
        last_reflection: ReflectionBundle | None = st.session_state.get("last_reflection")
        last_retain: RetainSummary | None = st.session_state.get("last_retain")

        if last_retain and last_retain.bank_id == customer["hindsight_bank_id"]:
            st.success(
                f"**Retain** → Stored {last_retain.items_count} item(s) in `{last_retain.bank_id}`"
            )

        if last_reflection and last_reflection.bank_id == customer["hindsight_bank_id"]:
            with st.container(border=True):
                st.markdown("**Reflect Insight**")
                st.markdown(last_reflection.text)
                if last_reflection.evidence_memories:
                    st.caption(
                        f"Grounded in {len(last_reflection.evidence_memories)} Hindsight fact(s)"
                    )

        if last_recall and last_recall.bank_id == customer["hindsight_bank_id"]:
            st.markdown(f"**Recall Results** ({len(last_recall.items)} retrieved)")
            if not last_recall.items:
                st.caption("No matching memories returned for this query yet.")
            for item in last_recall.items[:6]:
                render_memory_card(
                    text=item.text,
                    memory_type=item.memory_type,
                    context=item.context,
                    tags=item.tags,
                    timestamp=item.occurred_start or item.mentioned_at,
                )
        else:
            st.info(
                "Send a message in the chat to inspect real-time **Recall**, **Reflect**, and **Retain** operations."
            )
