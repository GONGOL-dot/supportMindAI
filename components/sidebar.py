"""Sidebar navigation, customer selector, system status, and demo reset controls."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.config import AppConfig
from src.database import SupportDatabase
from src.memory_service import HindsightMemoryService, HindsightServiceError

from .ui_helpers import record_retention_activity, reset_ui_memory_state

NAV_PAGES = [
    "💬 Customer Support Chat",
    "🧠 Persistent Memory Dashboard",
    "⚡ Before & After Memory Demo",
    "🔮 Analytics & Reflection",
    "🗂️ Ticket History & CRM",
]


def render_sidebar(
    config: AppConfig,
    db: SupportDatabase,
    memory_service: HindsightMemoryService,
) -> tuple[str, dict[str, Any] | None, str, bool, str, bool]:
    """Render sidebar navigation, customer workspace, system checks, and reset controls."""
    with st.sidebar:
        st.title("🧠 SupportMind AI")
        st.caption("Hindsight + Groq + SQLite")

        nav_page = st.radio(
            "Navigation",
            options=NAV_PAGES,
            key="nav_page",
            label_visibility="collapsed",
        )

        st.divider()
        st.subheader("Customer Workspace")
        customers = db.list_customers()
        selected_customer: dict[str, Any] | None = None
        if customers:
            labels = [
                f"{c['name']} ({c['customer_code']}) — {c['company'] or c['plan_tier']}"
                for c in customers
            ]
            idx = st.selectbox(
                "Select Customer ID",
                range(len(customers)),
                format_func=lambda i: labels[i],
                key="active_customer_idx",
            )
            selected_customer = customers[idx]

            prev_code = st.session_state.get("_prev_customer_code")
            if prev_code and prev_code != selected_customer["customer_code"]:
                reset_ui_memory_state()
            st.session_state["_prev_customer_code"] = selected_customer["customer_code"]

        hs_ok, hs_msg = memory_service.check_connection()

        with st.expander("➕ New Customer"):
            with st.form("new_customer_form", clear_on_submit=True):
                new_name = st.text_input("Full Name", placeholder="Aarav Sharma")
                new_email = st.text_input("Email", placeholder="aarav@acme.io")
                new_company = st.text_input("Company", placeholder="Acme Cloud")
                new_tier = st.selectbox("Plan Tier", ["Free", "Pro", "Enterprise"], index=1)
                submitted = st.form_submit_button("Create Customer & Hindsight Bank")
                if submitted:
                    if not new_name.strip() or not new_email.strip():
                        st.error("Name and email are required.")
                    else:
                        try:
                            created = db.create_customer(
                                name=new_name,
                                email=new_email,
                                company=new_company,
                                plan_tier=new_tier,
                            )
                            if hs_ok:
                                memory_service.ensure_customer_bank(created)
                            st.success(f"Created {created['name']} ({created['customer_code']})")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

        if selected_customer:
            with st.container(border=True):
                st.markdown(f"**{selected_customer['name']}** (`{selected_customer['customer_code']}`)")
                st.caption(
                    f"{selected_customer['email']}  \n"
                    f"Company: **{selected_customer.get('company') or 'N/A'}** • "
                    f"Plan: **{selected_customer['plan_tier']}**  \n"
                    f"Bank: `{selected_customer['hindsight_bank_id']}`"
                )
                if st.button(
                    "Seed Starter History (Hindsight retain)",
                    use_container_width=True,
                    disabled=not hs_ok,
                    help="Calls real Hindsight client.retain() to store starter history for this customer.",
                ):
                    try:
                        with st.spinner("Retaining starter customer history to Hindsight..."):
                            count = memory_service.seed_demo_memories_for_customer(selected_customer)
                        st.success(
                            f"Retained {count} memory item(s) into `{selected_customer['hindsight_bank_id']}`."
                        )
                    except HindsightServiceError as exc:
                        st.error(str(exc))

        st.divider()
        st.subheader("System Status")
        if hs_ok:
            st.success(f"Hindsight: {hs_msg}")
        else:
            st.error("Hindsight: Disconnected")
            with st.expander("How to start Hindsight", expanded=True):
                st.code(hs_msg, language="text")
                st.markdown(
                    """
                    **Option 1 — Local Hindsight with Groq:**
                    ```powershell
                    pip install hindsight-api
                    $env:HINDSIGHT_API_LLM_PROVIDER="groq"
                    $env:HINDSIGHT_API_LLM_API_KEY="your_groq_key"
                    hindsight-api --port 8888
                    ```
                    **Option 2 — Docker:**
                    ```powershell
                    docker run -p 8888:8888 -e HINDSIGHT_API_LLM_PROVIDER=groq -e HINDSIGHT_API_LLM_API_KEY=your_groq_key ghcr.io/vectorize-io/hindsight:latest
                    ```
                    **Option 3 — Hindsight Cloud:**
                    Set `HINDSIGHT_BASE_URL=https://api.hindsight.vectorize.io` and `HINDSIGHT_API_KEY` in `.env`.
                    """
                )

        if config.has_groq_key:
            st.success("Groq API: Configured")
        else:
            st.warning("Groq API: Missing GROQ_API_KEY in .env")

        model_options = list(
            dict.fromkeys(
                [
                    config.groq_model,
                    "llama-3.3-70b-versatile",
                    "llama-3.1-8b-instant",
                    "openai/gpt-oss-120b",
                ]
            )
        )
        selected_model = str(st.selectbox("Groq Model", options=model_options, index=0))

        stats = db.get_crm_stats()
        c1, c2, c3 = st.columns(3)
        c1.metric("Customers", stats["customers"])
        c2.metric("Tickets", stats["tickets"])
        c3.metric("Open", stats["open_tickets"])

        with st.expander("Memory & Privacy Controls"):
            use_reflect_in_chat = st.toggle(
                "Enrich chat with Hindsight Reflect",
                value=True,
                help="Runs Hindsight reflect() alongside recall() for synthesized insights.",
            )
            recall_budget = st.select_slider(
                "Recall Budget",
                options=["low", "mid", "high"],
                value="mid",
            )
            st.caption(
                "🔒 Secrets (card numbers, CVVs, passwords, API keys) are automatically "
                "redacted before storage. Each customer uses an isolated Hindsight bank."
            )

            confirm_reset = st.checkbox("Confirm demo data reset", key="confirm_demo_reset")
            if st.button(
                "🗑️ Reset Demo Data",
                use_container_width=True,
                disabled=not confirm_reset,
                help="Resets SQLite demo records and deletes isolated Hindsight demo banks.",
            ):
                with st.spinner("Resetting SQLite CRM & Hindsight banks..."):
                    prior_banks = db.reset_demo_data()
                    deleted_banks = 0
                    if hs_ok:
                        for bid in prior_banks:
                            if memory_service.delete_customer_bank(bid):
                                deleted_banks += 1
                    reset_ui_memory_state()
                    st.session_state["retention_activity"] = []
                    st.session_state["demo_step1"] = None
                    st.session_state["demo_step2"] = None
                    st.session_state.pop("selected_ticket_id", None)
                st.success(
                    f"Demo data reset complete (cleared {deleted_banks} Hindsight bank(s) and re-seeded SQLite)."
                )
                st.rerun()

    return nav_page, selected_customer, selected_model, use_reflect_in_chat, recall_budget, hs_ok
