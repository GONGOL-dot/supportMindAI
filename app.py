"""SupportMind AI – Persistent Memory Customer Support Agent.

Streamlit application integrating:
- Hindsight by Vectorize (Retain, Recall, Reflect) for persistent AI memory
- Groq API for fast personalized support responses
- SQLite for structured customer & ticket records
- python-dotenv for environment configuration
"""

from __future__ import annotations

import streamlit as st

from components.analytics_reflection import render_analytics_reflection
from components.before_after_demo import render_before_after_demo
from components.chat_view import render_chat_view
from components.memory_dashboard import render_memory_dashboard
from components.sidebar import render_sidebar
from components.ticket_history import render_ticket_history
from components.ui_helpers import init_session_state, inject_css, render_page_header
from src.config import AppConfig, load_config
from src.database import SupportDatabase
from src.memory_service import HindsightMemoryService

st.set_page_config(
    page_title="SupportMind AI — Persistent Memory Support Agent",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_database(db_path: str) -> SupportDatabase:
    db = SupportDatabase(db_path)  # type: ignore[arg-type]
    db.seed_demo_data_if_empty()
    return db


def get_memory_service(config: AppConfig) -> HindsightMemoryService:
    return HindsightMemoryService(
        base_url=config.hindsight_base_url,
        api_key=config.hindsight_api_key,
    )


def main() -> None:
    inject_css()
    init_session_state()

    config = load_config()
    db = get_database(str(config.sqlite_db_path))
    memory_service = get_memory_service(config)

    nav_page, customer, selected_model, use_reflect_in_chat, recall_budget, hs_ok = render_sidebar(
        config=config,
        db=db,
        memory_service=memory_service,
    )

    render_page_header(customer=customer)

    if not customer:
        st.warning("Create a customer in the sidebar to begin.")
        return

    if nav_page == "💬 Customer Support Chat":
        render_chat_view(
            config=config,
            db=db,
            memory_service=memory_service,
            customer=customer,
            selected_model=selected_model,
            use_reflect_in_chat=use_reflect_in_chat,
            recall_budget=recall_budget,
            hs_ok=hs_ok,
        )
    elif nav_page == "🧠 Persistent Memory Dashboard":
        render_memory_dashboard(
            db=db,
            memory_service=memory_service,
            customer=customer,
            hs_ok=hs_ok,
        )
    elif nav_page == "⚡ Before & After Memory Demo":
        render_before_after_demo(
            config=config,
            db=db,
            memory_service=memory_service,
            hs_ok=hs_ok,
            selected_model=selected_model,
        )
    elif nav_page == "🔮 Analytics & Reflection":
        render_analytics_reflection(
            db=db,
            memory_service=memory_service,
            customer=customer,
            hs_ok=hs_ok,
        )
    elif nav_page == "🗂️ Ticket History & CRM":
        render_ticket_history(
            db=db,
            customer=customer,
        )


if __name__ == "__main__":
    main()
