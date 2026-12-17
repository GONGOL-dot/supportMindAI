"""Ticket History & SQLite CRM inspection view."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.database import SupportDatabase


def render_ticket_history(db: SupportDatabase, customer: dict[str, Any]) -> None:
    """Inspect structured SQLite customer records, tickets, and transcripts."""
    st.subheader("Ticket History & CRM Records (SQLite)")
    st.info(
        "**Architecture Separation:** SQLite stores structured CRM profiles, ticket metadata, and "
        "raw transcripts (`customers`, `tickets`, `ticket_messages`). All semantic facts, preferences, "
        "entity graphs, and reflections are stored exclusively in **Hindsight by Vectorize**."
    )

    show_only_active = st.toggle(
        f"Filter tickets to active customer ({customer['name']} / {customer['customer_code']})",
        value=False,
    )

    customers = db.list_customers()
    tickets = db.list_tickets(customer_id=customer["id"] if show_only_active else None)

    st.markdown("#### Customers")
    if customers:
        st.dataframe(customers, use_container_width=True, hide_index=True)

    st.markdown("#### Support Tickets")
    if tickets:
        status_filter = st.multiselect(
            "Filter by Status",
            ["open", "in_progress", "resolved", "escalated"],
            default=["open", "in_progress", "resolved", "escalated"],
        )
        filtered = [t for t in tickets if t["status"] in status_filter]
        st.dataframe(filtered, use_container_width=True, hide_index=True)

        st.markdown("#### Ticket Transcript Inspector")
        if filtered:
            ticket_options = {
                f"{t['ticket_code']} — {t['subject']} ({t['customer_name']})": t["id"]
                for t in filtered
            }
            chosen_label = st.selectbox("Inspect Ticket Transcript", list(ticket_options.keys()))
            chosen_id = ticket_options[chosen_label]
            msgs = db.get_messages(chosen_id)
            if not msgs:
                st.caption("No messages recorded on this ticket yet.")
            for m in msgs:
                role_label = "Customer" if m["role"] == "customer" else "SupportMind AI"
                st.markdown(f"**{role_label}** (`{m['created_at']}`): {m['content']}")
    else:
        st.caption("No tickets match the current filter.")
