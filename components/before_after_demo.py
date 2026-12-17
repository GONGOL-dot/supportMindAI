"""Interactive Before-and-After Persistent Memory Demonstration (Payment Failure Scenario)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.config import AppConfig
from src.database import SupportDatabase
from src.llm_service import GroqServiceError, GroqSupportAgent
from src.memory_service import HindsightMemoryService, HindsightServiceError
from src.safety import sanitize_sensitive_data

from .ui_helpers import record_retention_activity, render_memory_card

DEFAULT_FIRST_MSG = (
    "Hi, our enterprise invoice payment of $2,400 just failed with a 3DS authentication timeout "
    "on our corporate Visa card. We need the seats unlocked today, and please note we prefer "
    "receiving async email invoice receipts at finance-ops@paygrid.in rather than phone callbacks."
)
DEFAULT_RESOLUTION = (
    "Resolved 3DS corporate card timeout by switching PayGrid Commerce to ACH/wire invoice settlement "
    "with immediate provisional seat activation; customer prefers async email receipts to "
    "finance-ops@paygrid.in and dislikes phone callbacks."
)
DEFAULT_SECOND_MSG = (
    "Hey, we're adding 25 more seats this month and our renewal payment just bounced again. "
    "How can we settle this quickly without delaying provisioning?"
)


def _find_demo_customer(db: SupportDatabase) -> dict[str, Any]:
    customers = db.list_customers()
    for c in customers:
        if c["email"].lower() == "rohan.kulkarni@paygrid.in":
            return c
    return customers[0]


def render_before_after_demo(
    config: AppConfig,
    db: SupportDatabase,
    memory_service: HindsightMemoryService,
    hs_ok: bool,
    selected_model: str,
) -> None:
    """Demonstrate Cold Start (Before) vs. Hindsight Persistent Memory (After) on a payment failure."""
    st.subheader("⚡ Before & After Memory Demo — Payment Failure Scenario")
    st.markdown(
        "Watch how **SupportMind AI** transforms from a stateless responder (Before) into a "
        "personalized support agent (After) using real **Hindsight `recall()`**, **`reflect()`**, "
        "and **`retain()`** operations."
    )

    demo_customer = _find_demo_customer(db)
    bank_id = demo_customer["hindsight_bank_id"]
    st.info(
        f"**Demo Customer:** {demo_customer['name']} (`{demo_customer['customer_code']}`) • "
        f"{demo_customer.get('company') or 'PayGrid Commerce'} • "
        f"Isolated Hindsight Bank: `{bank_id}`"
    )

    if not hs_ok:
        st.error("Connect the Hindsight server first to run the live Before & After Memory Demo.")
        return
    if not config.has_groq_key:
        st.warning("Configure `GROQ_API_KEY` in `.env` to run live Groq responses in this demo.")
        return

    if st.button("🧹 Prepare Fresh Demo (Reset Bank to 0 Memories)"):
        with st.spinner(f"Clearing Hindsight bank `{bank_id}` for a clean cold-start..."):
            memory_service.delete_customer_bank(bank_id)
            memory_service.ensure_customer_bank(demo_customer)
            st.session_state["demo_step1"] = None
            st.session_state["demo_step2"] = None
            st.session_state["dashboard_snapshot"] = {}
        st.success(f"Bank `{bank_id}` is fresh and empty — ready for Step 1!")

    col1, col2 = st.columns(2, gap="large")

    # ------------------------------------------------------------------
    # STEP 1: BEFORE (First Interaction — Payment Failure + Retain)
    # ------------------------------------------------------------------
    with col1:
        st.markdown("### 1️⃣ First Interaction (Before Memory)")
        st.caption("Customer reports a payment failure for the first time. Hindsight has 0 prior memories.")

        step1_msg = st.text_area(
            "Customer Message (Interaction 1)",
            value=DEFAULT_FIRST_MSG,
            height=110,
            key="demo_msg_1",
        )
        step1_res = st.text_area(
            "Verified Resolution to Retain",
            value=DEFAULT_RESOLUTION,
            height=90,
            key="demo_res_1",
        )

        if st.button("▶️ Run Interaction 1 (Cold Start + Retain)", type="primary", use_container_width=True):
            try:
                safe_msg = sanitize_sensitive_data(step1_msg).sanitized_text
                safe_res = sanitize_sensitive_data(step1_res).sanitized_text

                tickets = db.list_tickets(customer_id=demo_customer["id"])
                ticket = tickets[0] if tickets else db.create_ticket(
                    customer_id=demo_customer["id"],
                    subject="Enterprise seat upgrade payment failed at 3DS challenge",
                    category="Billing",
                    priority="High",
                )

                with st.spinner("Step 1a: Checking Hindsight recall() before first reply..."):
                    recall_before = memory_service.recall_memories(
                        customer=demo_customer,
                        query=safe_msg,
                        budget="low",
                    )

                with st.spinner("Step 1b: Generating first-time Groq response (no prior history)..."):
                    agent = GroqSupportAgent(api_key=config.groq_api_key, model=selected_model)
                    reply1 = agent.generate_reply(
                        customer=demo_customer,
                        ticket=ticket,
                        conversation_history=[],
                        user_message=safe_msg,
                        recall_bundle=recall_before,
                        reflection_bundle=None,
                    )

                with st.spinner("Step 1c: Retaining issue, preference, and resolution in Hindsight..."):
                    retain_chat = memory_service.retain_interaction(
                        customer=demo_customer,
                        ticket=ticket,
                        customer_message=safe_msg,
                        assistant_response=reply1.content,
                        extra_tags=["billing", "payment-failure"],
                    )
                    retain_fix = memory_service.retain_ticket_resolution(
                        customer=demo_customer,
                        ticket=ticket,
                        resolution_summary=safe_res,
                    )
                    record_retention_activity(retain_chat, label="Demo Interaction 1 chat")
                    record_retention_activity(retain_fix, label="Demo Interaction 1 resolution")

                db.add_message(ticket["id"], "customer", safe_msg)
                db.add_message(
                    ticket["id"],
                    "assistant",
                    reply1.content,
                    recalled_count=len(recall_before.items),
                    retained_to_hindsight=True,
                )
                db.update_ticket_status(ticket["id"], "resolved", safe_res)

                st.session_state["demo_step1"] = {
                    "recalled_count": len(recall_before.items),
                    "reply": reply1.content,
                    "retained_items": retain_chat.items_count + retain_fix.items_count,
                    "ticket_code": ticket["ticket_code"],
                }
                st.session_state["dashboard_snapshot"] = {}
            except (HindsightServiceError, GroqServiceError) as exc:
                st.error(str(exc))

        s1 = st.session_state.get("demo_step1")
        if s1:
            st.metric("Memories Recalled (Before)", s1["recalled_count"])
            with st.container(border=True):
                st.markdown("**Assistant Response (Cold Start):**")
                st.markdown(s1["reply"])
            st.success(
                f"Retained **{s1['retained_items']}** memory item(s) (payment failure, 3DS root cause, "
                f"ACH/wire fix, email preference) into `{bank_id}`."
            )

    # ------------------------------------------------------------------
    # STEP 2: AFTER (Returning Customer — Related Question + Recall)
    # ------------------------------------------------------------------
    with col2:
        st.markdown("### 2️⃣ Returning Customer (After Hindsight Memory)")
        st.caption("Same customer returns in a new ticket with a related renewal payment question.")

        step2_msg = st.text_area(
            "Customer Message (Interaction 2 — New Session)",
            value=DEFAULT_SECOND_MSG,
            height=110,
            key="demo_msg_2",
        )

        if st.button("▶️ Run Interaction 2 (Recall + Personalized Reply)", type="primary", use_container_width=True):
            try:
                safe_msg2 = sanitize_sensitive_data(step2_msg).sanitized_text
                new_ticket = db.create_ticket(
                    customer_id=demo_customer["id"],
                    subject="Renewal payment bounced during 25-seat expansion",
                    category="Billing",
                    priority="High",
                )

                with st.spinner("Step 2a: Recalling prior payment issue & preferences from Hindsight..."):
                    recall_after = memory_service.recall_memories(
                        customer=demo_customer,
                        query=safe_msg2,
                        budget="mid",
                    )

                with st.spinner("Step 2b: Running Hindsight reflect() for tailored recommendation..."):
                    reflect_after = memory_service.reflect_insights(
                        customer=demo_customer,
                        query=(
                            f"What earlier payment failure, preferred settlement workaround, and "
                            f"communication preference apply to {demo_customer['name']}'s question: {safe_msg2}"
                        ),
                        budget="low",
                    )

                with st.spinner("Step 2c: Generating personalized Groq response with recalled memories..."):
                    agent = GroqSupportAgent(api_key=config.groq_api_key, model=selected_model)
                    reply2 = agent.generate_reply(
                        customer=demo_customer,
                        ticket=new_ticket,
                        conversation_history=[],
                        user_message=safe_msg2,
                        recall_bundle=recall_after,
                        reflection_bundle=reflect_after,
                    )

                retain2 = memory_service.retain_interaction(
                    customer=demo_customer,
                    ticket=new_ticket,
                    customer_message=safe_msg2,
                    assistant_response=reply2.content,
                    extra_tags=["billing", "returning-customer"],
                )
                record_retention_activity(retain2, label="Demo Interaction 2 chat")

                db.add_message(new_ticket["id"], "customer", safe_msg2)
                db.add_message(
                    new_ticket["id"],
                    "assistant",
                    reply2.content,
                    recalled_count=len(recall_after.items),
                    retained_to_hindsight=True,
                )

                st.session_state["demo_step2"] = {
                    "recall_bundle": recall_after,
                    "reflect_text": reflect_after.text,
                    "reply": reply2.content,
                    "ticket_code": new_ticket["ticket_code"],
                }
                st.session_state["dashboard_snapshot"] = {}
            except (HindsightServiceError, GroqServiceError) as exc:
                st.error(str(exc))

        s2 = st.session_state.get("demo_step2")
        if s2:
            rb = s2["recall_bundle"]
            st.metric("Memories Recalled (After)", len(rb.items))
            with st.container(border=True):
                st.markdown("**Personalized Assistant Response (With Hindsight Memory):**")
                st.markdown(s2["reply"])

            st.markdown(f"**Which Memories Were Recalled ({len(rb.items)}):**")
            if rb.items:
                for item in rb.items[:6]:
                    render_memory_card(
                        text=item.text,
                        memory_type=item.memory_type,
                        context=item.context,
                        tags=item.tags,
                        timestamp=item.occurred_start or item.mentioned_at,
                    )
            else:
                st.warning("No memories recalled yet — run Interaction 1 first so Hindsight retains the issue.")

            if s2.get("reflect_text"):
                with st.expander("Hindsight Reflect Insight Used"):
                    st.markdown(s2["reflect_text"])
