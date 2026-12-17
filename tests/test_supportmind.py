"""Unit tests for SupportMind AI."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from hindsight_client import Hindsight

from src.config import load_config
from src.database import SupportDatabase
from src.llm_service import GroqServiceError, GroqSupportAgent, build_support_messages
from src.memory_service import (
    HindsightMemoryService,
    HindsightServiceError,
    RecallBundle,
    RecalledMemoryItem,
    ReflectionBundle,
)
from src.safety import sanitize_sensitive_data


class TestSafetyRedaction(unittest.TestCase):
    def test_redacts_card_cvv_password_and_api_keys(self) -> None:
        raw = (
            "Card 4532 1234 5678 9012 failed, cvv: 412, "
            "password=MySecret99, api_key=gsk_abcdefghijklmnopqrstuvwxyz123456."
        )
        # Note: 4532123456789012 fails Luhn? Let's test a Luhn-valid test number 4111111111111111
        raw_luhn = (
            "Card 4111 1111 1111 1111 failed, cvv: 412, "
            "password=MySecret99, key gsk_abcdefghijklmnopqrstuvwxyz123456."
        )
        res = sanitize_sensitive_data(raw_luhn)
        self.assertTrue(res.had_redactions)
        self.assertIn("[REDACTED_CARD_NUMBER]", res.sanitized_text)
        self.assertIn("[REDACTED_CVV]", res.sanitized_text)
        self.assertIn("[REDACTED_PASSWORD]", res.sanitized_text)
        self.assertIn("[REDACTED_API_KEY]", res.sanitized_text)
        self.assertNotIn("4111", res.sanitized_text)
        self.assertNotIn("MySecret99", res.sanitized_text)
        self.assertNotIn("gsk_abcdefghijklmnopqrstuvwxyz", res.sanitized_text)

    def test_preserves_normal_support_identifiers(self) -> None:
        safe = "Ticket TKT-2001 for FinPulse GSTIN 29AABCF1234D1Z5 returned HTTP 401."
        res = sanitize_sensitive_data(safe)
        self.assertFalse(res.had_redactions)
        self.assertEqual(res.sanitized_text, safe)


class TestSupportDatabase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test_supportmind.db"
        self.db = SupportDatabase(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_customer_ticket_and_messages_lifecycle(self) -> None:
        cust = self.db.create_customer(
            name="Test User",
            email="test@example.com",
            company="TestCo",
            plan_tier="Enterprise",
        )
        self.assertEqual(cust["customer_code"], "CUST-1001")
        self.assertEqual(cust["hindsight_bank_id"], "supportmind-cust-1001")

        with self.assertRaises(ValueError):
            self.db.create_customer(name="Dup", email="TEST@example.com")

        ticket = self.db.create_ticket(
            customer_id=cust["id"],
            subject="Webhook 401 errors",
            category="API & Webhooks",
            priority="High",
        )
        self.assertEqual(ticket["ticket_code"], "TKT-2001")
        self.assertEqual(ticket["status"], "open")

        self.db.add_message(ticket["id"], "customer", "My webhook signature fails.")
        self.db.add_message(
            ticket["id"],
            "assistant",
            "Check raw request body bytes.",
            recalled_count=2,
            retained_to_hindsight=True,
        )
        msgs = self.db.get_messages(ticket["id"])
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "customer")
        self.assertEqual(msgs[1]["recalled_count"], 2)
        self.assertEqual(msgs[1]["retained_to_hindsight"], 1)

        updated = self.db.update_ticket_status(
            ticket["id"], "resolved", "Verified raw body HMAC."
        )
        self.assertIsNotNone(updated)
        self.assertEqual(updated["status"], "resolved")
        self.assertIn("HMAC", updated["resolution_summary"])

    def test_demo_seed_reset_and_analytics(self) -> None:
        first = self.db.seed_demo_data_if_empty()
        second = self.db.seed_demo_data_if_empty()
        self.assertTrue(first)
        self.assertFalse(second)
        self.assertEqual(len(self.db.list_customers()), 4)

        analytics = self.db.get_ticket_analytics()
        self.assertIn("Billing", analytics["by_category"])
        self.assertGreaterEqual(sum(analytics["by_status"].values()), 5)

        prior_banks = self.db.reset_demo_data()
        self.assertEqual(len(prior_banks), 4)
        self.assertEqual(len(self.db.list_customers()), 4)


class TestHindsightMemoryService(unittest.TestCase):
    def setUp(self) -> None:
        self.service = HindsightMemoryService(base_url="http://127.0.0.1:59999", timeout=1.0)
        self.customer = {
            "customer_code": "CUST-1001",
            "name": "Priya Nair",
            "email": "priya@finpulse.io",
            "company": "FinPulse",
            "plan_tier": "Enterprise",
            "hindsight_bank_id": "supportmind-cust-1001",
        }
        self.ticket = {
            "ticket_code": "TKT-2001",
            "subject": "Webhook signature issue",
            "category": "API & Webhooks",
            "priority": "High",
            "status": "open",
        }

    def tearDown(self) -> None:
        self.service.close()

    def test_uses_real_hindsight_client(self) -> None:
        self.assertIsInstance(self.service.client, Hindsight)

    def test_unreachable_server_reports_error_without_faking(self) -> None:
        ok, msg = self.service.check_connection()
        self.assertFalse(ok)
        self.assertIn("Unreachable", msg)

        with self.assertRaises(HindsightServiceError):
            self.service.recall_memories(self.customer, "webhook")

    def test_retain_recall_reflect_and_redaction_delegate_to_sdk(self) -> None:
        mock_client = MagicMock(spec=Hindsight)
        mock_client.retain.return_value = SimpleNamespace(
            success=True, items_count=1, operation_id="op-1"
        )
        recall_resp = SimpleNamespace(
            results=[
                SimpleNamespace(
                    id="mem-1",
                    text="Uses FastAPI behind Cloudflare Workers.",
                    type="world",
                    context="tech stack",
                    occurred_start=None,
                    mentioned_at="2026-12-17T10:00:00Z",
                    tags=["tech-stack"],
                    entities=["FastAPI"],
                    scores={"final": 0.91},
                )
            ],
            entities={},
        )
        recall_resp.to_prompt_string = lambda: 'FACTS:\n[{"text": "Uses FastAPI behind Cloudflare Workers."}]'
        mock_client.recall.return_value = recall_resp
        mock_client.reflect.return_value = SimpleNamespace(
            text="Priya runs FastAPI and prefers concise CLI steps.",
            based_on=SimpleNamespace(
                memories=[
                    SimpleNamespace(
                        id="mem-1",
                        type="world",
                        text="Uses FastAPI behind Cloudflare Workers.",
                        context="tech stack",
                        tags=["tech-stack"],
                    )
                ],
                mental_models=[],
                directives=[],
            ),
        )
        self.service._client = mock_client

        ret = self.service.retain_interaction(
            customer=self.customer,
            ticket=self.ticket,
            customer_message="Webhooks fail with 401. My key is gsk_secretkey1234567890",
            assistant_response="Verify raw request.body() bytes.",
        )
        self.assertTrue(ret.success)
        self.assertIn("api_key", ret.redacted_categories)
        retain_kwargs = mock_client.retain.call_args.kwargs
        self.assertNotIn("gsk_secretkey1234567890", retain_kwargs["content"])
        mock_client.create_bank.assert_called()
        mock_client.retain.assert_called_once()

        rec = self.service.recall_memories(self.customer, "webhook 401")
        self.assertEqual(len(rec.items), 1)
        self.assertEqual(rec.items[0].memory_type, "world")
        mock_client.recall.assert_called_once()

        ref = self.service.reflect_insights(self.customer, "Summarize customer preferences")
        self.assertIn("FastAPI", ref.text)
        self.assertEqual(len(ref.evidence_memories), 1)
        mock_client.reflect.assert_called_once()

        self.assertTrue(self.service.delete_customer_bank("supportmind-cust-1001"))
        mock_client.delete_bank.assert_called_once_with("supportmind-cust-1001")


class TestGroqServiceAndConfig(unittest.TestCase):
    def test_missing_groq_key_raises(self) -> None:
        with self.assertRaises(GroqServiceError):
            GroqSupportAgent(api_key="")

    def test_build_support_messages_injects_hindsight_memory(self) -> None:
        customer = {
            "name": "Priya Nair",
            "customer_code": "CUST-1001",
            "company": "FinPulse",
            "plan_tier": "Enterprise",
        }
        ticket = {
            "ticket_code": "TKT-2009",
            "subject": "Secret rotation 401",
            "category": "API & Webhooks",
            "priority": "High",
            "status": "open",
        }
        recall = RecallBundle(
            query="secret rotation",
            bank_id="supportmind-cust-1001",
            items=[
                RecalledMemoryItem(
                    id="1",
                    text="Fixed previously by verifying raw request.body() bytes.",
                    memory_type="experience",
                )
            ],
            entity_summaries={},
            prompt_context="FACTS: Fixed previously by verifying raw request.body() bytes.",
        )
        reflection = ReflectionBundle(
            query="prefs",
            bank_id="supportmind-cust-1001",
            text="Prefers concise code-first answers.",
            evidence_memories=[],
            mental_models=[],
            directives=[],
        )
        msgs = build_support_messages(
            customer=customer,
            ticket=ticket,
            conversation_history=[],
            user_message="Why am I seeing 401 again?",
            recall_bundle=recall,
            reflection_bundle=reflection,
        )
        combined = "\n".join(m["content"] for m in msgs)
        self.assertIn("raw request.body() bytes", combined)
        self.assertIn("Prefers concise code-first answers", combined)
        self.assertEqual(msgs[-1]["role"], "user")

    def test_load_config_defaults(self) -> None:
        cfg = load_config()
        self.assertTrue(cfg.hindsight_base_url.startswith("http"))
        self.assertTrue(cfg.groq_model)


if __name__ == "__main__":
    unittest.main()
