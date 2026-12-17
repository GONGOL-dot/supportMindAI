"""SQLite persistence layer for customer and support ticket records.

Note: SQLite stores only structured CRM entities (customers, tickets, and
ticket message transcripts). Persistent AI memory (facts, preferences, issues,
solutions, observations, and reflections) is stored exclusively in Hindsight.
"""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def utc_now_iso() -> str:
    """Return current UTC timestamp as an ISO-8601 string."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_bank_id(customer_code: str) -> str:
    """Build a valid Hindsight bank_id for a customer."""
    slug = re.sub(r"[^a-z0-9_-]+", "-", customer_code.lower()).strip("-")
    return f"supportmind-{slug}"


class SupportDatabase:
    """Manages SQLite storage for customers, tickets, and ticket transcripts."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    company TEXT NOT NULL DEFAULT '',
                    plan_tier TEXT NOT NULL DEFAULT 'Pro',
                    hindsight_bank_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_code TEXT NOT NULL UNIQUE,
                    customer_id INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Technical',
                    priority TEXT NOT NULL DEFAULT 'Medium',
                    status TEXT NOT NULL DEFAULT 'open',
                    resolution_summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS ticket_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticket_id INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('customer', 'assistant')),
                    content TEXT NOT NULL,
                    recalled_count INTEGER NOT NULL DEFAULT 0,
                    retained_to_hindsight INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (ticket_id) REFERENCES tickets(id) ON DELETE CASCADE
                );
                """
            )

    def _next_code(self, conn: sqlite3.Connection, table: str, prefix: str, start: int) -> str:
        row = conn.execute(f"SELECT COALESCE(MAX(id), 0) AS max_id FROM {table}").fetchone()
        next_num = start + int(row["max_id"]) + 1
        return f"{prefix}-{next_num}"

    def create_customer(
        self,
        name: str,
        email: str,
        company: str = "",
        plan_tier: str = "Pro",
    ) -> dict[str, Any]:
        """Insert a new customer record and return it as a dictionary."""
        now = utc_now_iso()
        clean_email = email.strip().lower()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM customers WHERE email = ?", (clean_email,)
            ).fetchone()
            if existing:
                raise ValueError(f"A customer with email '{clean_email}' already exists.")

            customer_code = self._next_code(conn, "customers", "CUST", 1000)
            bank_id = make_bank_id(customer_code)
            cursor = conn.execute(
                """
                INSERT INTO customers (
                    customer_code, name, email, company, plan_tier,
                    hindsight_bank_id, created_at, last_seen_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    customer_code,
                    name.strip(),
                    clean_email,
                    company.strip(),
                    plan_tier.strip() or "Pro",
                    bank_id,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM customers WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_customers(self) -> list[dict[str, Any]]:
        """List all customers ordered by most recently seen."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.*,
                       COUNT(t.id) AS ticket_count,
                       SUM(CASE WHEN t.status != 'resolved' THEN 1 ELSE 0 END) AS open_ticket_count
                FROM customers c
                LEFT JOIN tickets t ON t.customer_id = c.id
                GROUP BY c.id
                ORDER BY c.last_seen_at DESC, c.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_customer(self, customer_id: int) -> dict[str, Any] | None:
        """Fetch a single customer by primary key."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
            return dict(row) if row else None

    def touch_customer(self, customer_id: int) -> None:
        """Update customer's last_seen_at timestamp."""
        with self._connect() as conn:
            conn.execute(
                "UPDATE customers SET last_seen_at = ? WHERE id = ?",
                (utc_now_iso(), customer_id),
            )

    def create_ticket(
        self,
        customer_id: int,
        subject: str,
        category: str = "Technical",
        priority: str = "Medium",
        status: str = "open",
        resolution_summary: str = "",
    ) -> dict[str, Any]:
        """Create a new support ticket for a customer."""
        now = utc_now_iso()
        with self._connect() as conn:
            ticket_code = self._next_code(conn, "tickets", "TKT", 2000)
            cursor = conn.execute(
                """
                INSERT INTO tickets (
                    ticket_code, customer_id, subject, category, priority,
                    status, resolution_summary, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_code,
                    customer_id,
                    subject.strip(),
                    category,
                    priority,
                    status,
                    resolution_summary.strip(),
                    now,
                    now,
                ),
            )
            conn.execute(
                "UPDATE customers SET last_seen_at = ? WHERE id = ?", (now, customer_id)
            )
            row = conn.execute(
                "SELECT * FROM tickets WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return dict(row)

    def list_tickets(self, customer_id: int | None = None) -> list[dict[str, Any]]:
        """List tickets, optionally filtered by customer_id."""
        with self._connect() as conn:
            if customer_id is not None:
                rows = conn.execute(
                    """
                    SELECT t.*, c.name AS customer_name, c.customer_code, c.email AS customer_email
                    FROM tickets t
                    JOIN customers c ON c.id = t.customer_id
                    WHERE t.customer_id = ?
                    ORDER BY t.updated_at DESC, t.id DESC
                    """,
                    (customer_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT t.*, c.name AS customer_name, c.customer_code, c.email AS customer_email
                    FROM tickets t
                    JOIN customers c ON c.id = t.customer_id
                    ORDER BY t.updated_at DESC, t.id DESC
                    """
                ).fetchall()
            return [dict(r) for r in rows]

    def get_ticket(self, ticket_id: int) -> dict[str, Any] | None:
        """Fetch a single ticket by ID."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
            return dict(row) if row else None

    def update_ticket_status(
        self,
        ticket_id: int,
        status: str,
        resolution_summary: str | None = None,
    ) -> dict[str, Any] | None:
        """Update ticket status and optional resolution summary."""
        now = utc_now_iso()
        with self._connect() as conn:
            if resolution_summary is not None:
                conn.execute(
                    """
                    UPDATE tickets
                    SET status = ?, resolution_summary = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (status, resolution_summary.strip(), now, ticket_id),
                )
            else:
                conn.execute(
                    "UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                    (status, now, ticket_id),
                )
            row = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
            return dict(row) if row else None

    def add_message(
        self,
        ticket_id: int,
        role: str,
        content: str,
        recalled_count: int = 0,
        retained_to_hindsight: bool = False,
    ) -> dict[str, Any]:
        """Append a customer or assistant message to a ticket transcript."""
        now = utc_now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO ticket_messages (
                    ticket_id, role, content, recalled_count,
                    retained_to_hindsight, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    role,
                    content,
                    recalled_count,
                    1 if retained_to_hindsight else 0,
                    now,
                ),
            )
            conn.execute(
                "UPDATE tickets SET updated_at = ? WHERE id = ?", (now, ticket_id)
            )
            row = conn.execute(
                "SELECT * FROM ticket_messages WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            return dict(row)

    def get_messages(self, ticket_id: int) -> list[dict[str, Any]]:
        """Return ordered messages for a ticket."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ticket_messages WHERE ticket_id = ? ORDER BY id ASC",
                (ticket_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_crm_stats(self) -> dict[str, int]:
        """Return basic CRM counts for dashboard metrics."""
        with self._connect() as conn:
            customers = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            tickets = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
            open_tickets = conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE status != 'resolved'"
            ).fetchone()[0]
            messages = conn.execute("SELECT COUNT(*) FROM ticket_messages").fetchone()[0]
            return {
                "customers": int(customers),
                "tickets": int(tickets),
                "open_tickets": int(open_tickets),
                "messages": int(messages),
            }

    def get_ticket_analytics(self, customer_id: int | None = None) -> dict[str, Any]:
        """Return aggregated ticket and memory-usage analytics from SQLite."""
        where_ticket = "WHERE customer_id = ?" if customer_id is not None else ""
        params: tuple[Any, ...] = (customer_id,) if customer_id is not None else ()
        with self._connect() as conn:
            status_rows = conn.execute(
                f"SELECT status, COUNT(*) AS cnt FROM tickets {where_ticket} GROUP BY status",
                params,
            ).fetchall()
            category_rows = conn.execute(
                f"SELECT category, COUNT(*) AS cnt FROM tickets {where_ticket} GROUP BY category ORDER BY cnt DESC",
                params,
            ).fetchall()
            priority_rows = conn.execute(
                f"SELECT priority, COUNT(*) AS cnt FROM tickets {where_ticket} GROUP BY priority",
                params,
            ).fetchall()

            if customer_id is not None:
                msg_stats = conn.execute(
                    """
                    SELECT COUNT(*) AS total_messages,
                           COALESCE(SUM(m.recalled_count), 0) AS total_recalled,
                           COALESCE(SUM(m.retained_to_hindsight), 0) AS total_retained_turns
                    FROM ticket_messages m
                    JOIN tickets t ON t.id = m.ticket_id
                    WHERE t.customer_id = ?
                    """,
                    (customer_id,),
                ).fetchone()
            else:
                msg_stats = conn.execute(
                    """
                    SELECT COUNT(*) AS total_messages,
                           COALESCE(SUM(recalled_count), 0) AS total_recalled,
                           COALESCE(SUM(retained_to_hindsight), 0) AS total_retained_turns
                    FROM ticket_messages
                    """
                ).fetchone()

        return {
            "by_status": {r["status"]: int(r["cnt"]) for r in status_rows},
            "by_category": {r["category"]: int(r["cnt"]) for r in category_rows},
            "by_priority": {r["priority"]: int(r["cnt"]) for r in priority_rows},
            "total_messages": int(msg_stats["total_messages"] or 0),
            "total_recalled": int(msg_stats["total_recalled"] or 0),
            "total_retained_turns": int(msg_stats["total_retained_turns"] or 0),
        }

    def reset_demo_data(self) -> list[str]:
        """Clear all SQLite CRM records and re-seed fresh demo data.

        Returns the list of Hindsight bank IDs that existed prior to reset so
        the caller can also clean up isolated Hindsight memory banks.
        """
        with self._connect() as conn:
            bank_rows = conn.execute("SELECT hindsight_bank_id FROM customers").fetchall()
            prior_bank_ids = [str(r["hindsight_bank_id"]) for r in bank_rows]
            conn.execute("DELETE FROM ticket_messages")
            conn.execute("DELETE FROM tickets")
            conn.execute("DELETE FROM customers")
            conn.execute(
                "DELETE FROM sqlite_sequence WHERE name IN ('customers', 'tickets', 'ticket_messages')"
            )

        self.seed_demo_data_if_empty()
        return prior_bank_ids

    def seed_demo_data_if_empty(self) -> bool:
        """Populate starter SQLite customer and ticket records on first launch."""
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            if count > 0:
                return False

        demo_customers = [
            {
                "name": "Priya Nair",
                "email": "priya.nair@finpulse.io",
                "company": "FinPulse Analytics",
                "plan_tier": "Enterprise",
                "tickets": [
                    {
                        "subject": "Webhook signature verification failing on rotated secrets",
                        "category": "API & Webhooks",
                        "priority": "High",
                        "status": "resolved",
                        "resolution_summary": (
                            "Customer uses FastAPI behind Cloudflare Workers. Fixed by reading raw "
                            "request body bytes before JSON parsing and keeping the secondary "
                            "HMAC-SHA256 secret active for a 24-hour rotation window."
                        ),
                    },
                    {
                        "subject": "Monthly invoice PDF missing GSTIN tax ID",
                        "category": "Billing",
                        "priority": "Medium",
                        "status": "resolved",
                        "resolution_summary": (
                            "Added FinPulse GSTIN to Billing Profile > Tax Identifiers and "
                            "regenerated invoice INV-8841."
                        ),
                    },
                ],
            },
            {
                "name": "Marcus Vance",
                "email": "mvance@cloudforge.dev",
                "company": "CloudForge Systems",
                "plan_tier": "Pro",
                "tickets": [
                    {
                        "subject": "SSO SAML assertion rejected by Okta IdP",
                        "category": "Authentication",
                        "priority": "High",
                        "status": "resolved",
                        "resolution_summary": (
                            "Okta metadata URL had clock skew > 120s and NameID was set to "
                            "username instead of emailAddress. Switched NameID format to Email."
                        ),
                    }
                ],
            },
            {
                "name": "Elena Rostova",
                "email": "elena@novahealth.org",
                "company": "NovaHealth Clinics",
                "plan_tier": "Enterprise",
                "tickets": [
                    {
                        "subject": "HIPAA BAA & EU data residency configuration",
                        "category": "Compliance",
                        "priority": "Medium",
                        "status": "resolved",
                        "resolution_summary": (
                            "Pinned workspace storage to eu-central-1 and executed BAA addendum."
                        ),
                    }
                ],
            },
            {
                "name": "Rohan Kulkarni",
                "email": "rohan.kulkarni@paygrid.in",
                "company": "PayGrid Commerce",
                "plan_tier": "Enterprise",
                "tickets": [
                    {
                        "subject": "Enterprise seat upgrade payment failed at 3DS challenge",
                        "category": "Billing",
                        "priority": "High",
                        "status": "open",
                        "resolution_summary": "",
                    }
                ],
            },
        ]

        for entry in demo_customers:
            customer = self.create_customer(
                name=entry["name"],
                email=entry["email"],
                company=entry["company"],
                plan_tier=entry["plan_tier"],
            )
            for t in entry["tickets"]:
                ticket = self.create_ticket(
                    customer_id=customer["id"],
                    subject=t["subject"],
                    category=t["category"],
                    priority=t["priority"],
                    status=t["status"],
                    resolution_summary=t["resolution_summary"],
                )
                if t["resolution_summary"]:
                    self.add_message(
                        ticket_id=ticket["id"],
                        role="assistant",
                        content=f"Resolved: {t['resolution_summary']}",
                        retained_to_hindsight=False,
                    )
        return True
