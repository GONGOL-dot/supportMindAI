"""Real Hindsight by Vectorize persistent memory integration for SupportMind AI.

This module wraps the official ``hindsight-client`` SDK and implements the
three core Hindsight memory operations:
1. ``retain``  - store facts, preferences, issues, and proven solutions.
2. ``recall``  - multi-strategy retrieval (semantic, keyword, graph, temporal).
3. ``reflect`` - synthesize disposition-aware insights across customer history.

No Python dictionaries or SQLite tables are ever used as a substitute for
Hindsight memory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from hindsight_client import Hindsight

from .safety import sanitize_sensitive_data


class HindsightServiceError(RuntimeError):
    """Raised when a real Hindsight API call fails or the server is unreachable."""


@dataclass
class RecalledMemoryItem:
    """Normalized view of a single Hindsight RecallResult."""

    id: str
    text: str
    memory_type: str
    context: str | None = None
    occurred_start: str | None = None
    mentioned_at: str | None = None
    tags: list[str] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    scores: dict[str, Any] = field(default_factory=dict)


@dataclass
class RecallBundle:
    """Result returned from Hindsight ``recall()``."""

    query: str
    bank_id: str
    items: list[RecalledMemoryItem]
    entity_summaries: dict[str, str]
    prompt_context: str


@dataclass
class ReflectionBundle:
    """Result returned from Hindsight ``reflect()``."""

    query: str
    bank_id: str
    text: str
    evidence_memories: list[dict[str, Any]]
    mental_models: list[str]
    directives: list[str]


@dataclass
class RetainSummary:
    """Result returned from Hindsight ``retain()``."""

    success: bool
    bank_id: str
    items_count: int
    operation_id: str | None = None
    context: str | None = None
    timestamp: str | None = None
    redacted_categories: list[str] = field(default_factory=list)


DEFAULT_RETAIN_MISSION = (
    "Extract durable customer support memories: technical environment and stack "
    "(OS, frameworks, cloud, IdP, SDK versions), stated communication preferences "
    "(tone, format, timezone, escalation rules), reported issues and root causes, "
    "troubleshooting steps that failed, and solutions or workarounds that succeeded."
)

DEFAULT_REFLECT_MISSION = (
    "You are SupportMind AI's customer memory analyst. Synthesize accurate, "
    "empathetic, and actionable insights from the customer's accumulated support "
    "history. Highlight recurring issues, proven fixes, failed approaches to avoid, "
    "and communication preferences."
)


def _format_dt(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


class HindsightMemoryService:
    """Persistent customer memory engine backed by Hindsight by Vectorize."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or None
        self.timeout = timeout
        self._client = Hindsight(
            base_url=self.base_url,
            api_key=self.api_key,
            timeout=self.timeout,
        )

    @property
    def client(self) -> Hindsight:
        """Expose underlying official Hindsight client."""
        return self._client

    def close(self) -> None:
        """Close underlying client connections."""
        self._client.close()

    def check_connection(self) -> tuple[bool, str]:
        """Verify live connectivity to the Hindsight server via ``get_version()``."""
        check_timeout = min(self.timeout, 3.0)
        probe_client = (
            self._client
            if self.timeout <= 3.0
            else Hindsight(
                base_url=self.base_url,
                api_key=self.api_key,
                timeout=check_timeout,
            )
        )
        try:
            version = probe_client.get_version()
            api_ver = getattr(version, "api_version", "unknown")
            return True, f"Connected (Hindsight API {api_ver})"
        except Exception as exc:
            return False, f"Unreachable ({self.base_url}): {exc}"
        finally:
            if probe_client is not self._client:
                try:
                    probe_client.close()
                except Exception:
                    pass

    def delete_customer_bank(self, bank_id: str) -> bool:
        """Delete an isolated customer memory bank in Hindsight (used on demo reset)."""
        try:
            self._client.delete_bank(bank_id)
            return True
        except Exception:
            return False

    def ensure_customer_bank(self, customer: dict[str, Any]) -> None:
        """Create or update the isolated Hindsight memory bank for a customer."""
        bank_id = customer["hindsight_bank_id"]
        background = (
            f"Customer: {customer['name']} ({customer['email']}). "
            f"Company: {customer.get('company') or 'N/A'}. "
            f"Plan tier: {customer.get('plan_tier') or 'Pro'}. "
            f"Customer code: {customer['customer_code']}."
        )
        try:
            self._client.create_bank(
                bank_id=bank_id,
                name=f"SupportMind - {customer['name']}",
                retain_mission=DEFAULT_RETAIN_MISSION,
                reflect_mission=DEFAULT_REFLECT_MISSION,
                enable_observations=True,
                background=background,
            )
        except Exception as exc:
            raise HindsightServiceError(
                f"Failed to initialize Hindsight bank '{bank_id}': {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # 1. RETAIN: Store important facts from customer conversations
    # ------------------------------------------------------------------
    def retain_interaction(
        self,
        customer: dict[str, Any],
        ticket: dict[str, Any],
        customer_message: str,
        assistant_response: str,
        extra_tags: list[str] | None = None,
    ) -> RetainSummary:
        """Retain a customer support exchange into the customer's Hindsight bank."""
        self.ensure_customer_bank(customer)
        bank_id = customer["hindsight_bank_id"]
        now = datetime.now(timezone.utc)

        safe_customer_msg = sanitize_sensitive_data(customer_message.strip())
        safe_assistant_msg = sanitize_sensitive_data(assistant_response.strip())
        redacted = sorted(
            set(safe_customer_msg.redacted_categories + safe_assistant_msg.redacted_categories)
        )

        transcript_content = (
            f"Support Ticket {ticket['ticket_code']} ({ticket['category']} | Priority: {ticket['priority']})\n"
            f"Subject: {ticket['subject']}\n"
            f"Customer ({customer['name']}): {safe_customer_msg.sanitized_text}\n"
            f"SupportMind AI: {safe_assistant_msg.sanitized_text}"
        )
        tags = [
            f"ticket:{ticket['ticket_code'].lower()}",
            f"category:{ticket['category'].lower().replace(' ', '-')}",
            f"status:{ticket['status'].lower()}",
        ]
        if extra_tags:
            tags.extend(extra_tags)

        ctx = f"Customer support conversation on ticket {ticket['ticket_code']}: {ticket['subject']}"
        try:
            res = self._client.retain(
                bank_id=bank_id,
                content=transcript_content,
                timestamp=now,
                context=ctx,
                document_id=f"{ticket['ticket_code']}-{int(now.timestamp())}",
                metadata={
                    "customer_code": str(customer["customer_code"]),
                    "ticket_code": str(ticket["ticket_code"]),
                    "category": str(ticket["category"]),
                    "status": str(ticket["status"]),
                },
                tags=sorted(set(tags)),
            )
            return RetainSummary(
                success=bool(getattr(res, "success", True)),
                bank_id=bank_id,
                items_count=int(getattr(res, "items_count", 1) or 1),
                operation_id=getattr(res, "operation_id", None),
                context=ctx,
                timestamp=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                redacted_categories=redacted,
            )
        except Exception as exc:
            raise HindsightServiceError(
                f"Hindsight retain() failed for bank '{bank_id}': {exc}"
            ) from exc

    def retain_fact(
        self,
        customer: dict[str, Any],
        content: str,
        context: str = "Support agent note",
        tags: list[str] | None = None,
        metadata: dict[str, str] | None = None,
        document_id: str | None = None,
    ) -> RetainSummary:
        """Retain an explicit fact, preference, or proven resolution in Hindsight."""
        self.ensure_customer_bank(customer)
        bank_id = customer["hindsight_bank_id"]
        now = datetime.now(timezone.utc)
        safe_content = sanitize_sensitive_data(content.strip())
        try:
            res = self._client.retain(
                bank_id=bank_id,
                content=safe_content.sanitized_text,
                timestamp=now,
                context=context,
                document_id=document_id,
                metadata=metadata,
                tags=tags,
            )
            return RetainSummary(
                success=bool(getattr(res, "success", True)),
                bank_id=bank_id,
                items_count=int(getattr(res, "items_count", 1) or 1),
                operation_id=getattr(res, "operation_id", None),
                context=context,
                timestamp=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                redacted_categories=safe_content.redacted_categories,
            )
        except Exception as exc:
            raise HindsightServiceError(
                f"Hindsight retain() failed for bank '{bank_id}': {exc}"
            ) from exc

    def retain_ticket_resolution(
        self,
        customer: dict[str, Any],
        ticket: dict[str, Any],
        resolution_summary: str,
    ) -> RetainSummary:
        """Store a verified resolution and successful solution in Hindsight."""
        content = (
            f"Resolved ticket {ticket['ticket_code']} ({ticket['subject']}) for "
            f"{customer['name']} at {customer.get('company') or 'their organization'}. "
            f"Category: {ticket['category']}. Successful solution: {resolution_summary.strip()}"
        )
        tags = [
            "resolved",
            "successful-solution",
            f"ticket:{ticket['ticket_code'].lower()}",
            f"category:{ticket['category'].lower().replace(' ', '-')}",
        ]
        return self.retain_fact(
            customer=customer,
            content=content,
            context=f"Ticket {ticket['ticket_code']} resolution",
            tags=tags,
            metadata={
                "ticket_code": str(ticket["ticket_code"]),
                "category": str(ticket["category"]),
                "outcome": "resolved",
            },
            document_id=f"{ticket['ticket_code']}-resolution",
        )

    # ------------------------------------------------------------------
    # 2. RECALL: Retrieve relevant memories when customer asks a question
    # ------------------------------------------------------------------
    def recall_memories(
        self,
        customer: dict[str, Any],
        query: str,
        types: list[str] | None = None,
        budget: str = "mid",
        max_tokens: int = 2048,
        tags: list[str] | None = None,
    ) -> RecallBundle:
        """Retrieve relevant memories from the customer's Hindsight bank."""
        self.ensure_customer_bank(customer)
        bank_id = customer["hindsight_bank_id"]
        try:
            response = self._client.recall(
                bank_id=bank_id,
                query=query.strip(),
                types=types,
                budget=budget,
                max_tokens=max_tokens,
                include_entities=True,
                tags=tags,
            )
        except Exception as exc:
            raise HindsightServiceError(
                f"Hindsight recall() failed for bank '{bank_id}': {exc}"
            ) from exc

        items: list[RecalledMemoryItem] = []
        for r in response.results or []:
            entities_list: list[str] = []
            for ent in getattr(r, "entities", None) or []:
                if isinstance(ent, str):
                    entities_list.append(ent)
                elif hasattr(ent, "name"):
                    entities_list.append(str(ent.name))
                elif isinstance(ent, dict) and "name" in ent:
                    entities_list.append(str(ent["name"]))
                else:
                    entities_list.append(str(ent))

            raw_scores = getattr(r, "scores", None)
            scores_dict: dict[str, Any] = {}
            if isinstance(raw_scores, dict):
                scores_dict = raw_scores
            elif raw_scores is not None and hasattr(raw_scores, "model_dump"):
                scores_dict = raw_scores.model_dump(exclude_none=True)

            items.append(
                RecalledMemoryItem(
                    id=str(getattr(r, "id", "")),
                    text=str(getattr(r, "text", "")),
                    memory_type=str(getattr(r, "type", "world") or "world"),
                    context=getattr(r, "context", None),
                    occurred_start=_format_dt(getattr(r, "occurred_start", None)),
                    mentioned_at=_format_dt(getattr(r, "mentioned_at", None)),
                    tags=list(getattr(r, "tags", None) or []),
                    entities=entities_list,
                    scores=scores_dict,
                )
            )

        entity_summaries: dict[str, str] = {}
        for name, state in (response.entities or {}).items():
            obs = getattr(state, "observations", None) or []
            if obs:
                entity_summaries[name] = str(getattr(obs[0], "text", ""))

        prompt_context = ""
        if items or entity_summaries:
            try:
                prompt_context = response.to_prompt_string()
            except Exception:
                prompt_context = "\n".join(
                    f"- [{item.memory_type}] {item.text}" for item in items
                )

        return RecallBundle(
            query=query,
            bank_id=bank_id,
            items=items,
            entity_summaries=entity_summaries,
            prompt_context=prompt_context,
        )

    # ------------------------------------------------------------------
    # 3. REFLECT: Generate useful insights from accumulated customer history
    # ------------------------------------------------------------------
    def reflect_insights(
        self,
        customer: dict[str, Any],
        query: str,
        budget: str = "mid",
        context: str | None = None,
        include_facts: bool = True,
    ) -> ReflectionBundle:
        """Synthesize higher-level customer insights via Hindsight ``reflect()``."""
        self.ensure_customer_bank(customer)
        bank_id = customer["hindsight_bank_id"]
        try:
            res = self._client.reflect(
                bank_id=bank_id,
                query=query.strip(),
                budget=budget,
                context=context,
                include_facts=include_facts,
            )
        except Exception as exc:
            raise HindsightServiceError(
                f"Hindsight reflect() failed for bank '{bank_id}': {exc}"
            ) from exc

        evidence_memories: list[dict[str, Any]] = []
        mental_models: list[str] = []
        directives: list[str] = []

        based_on = getattr(res, "based_on", None)
        if based_on is not None:
            for fact in getattr(based_on, "memories", None) or []:
                evidence_memories.append(
                    {
                        "id": str(getattr(fact, "id", "")),
                        "type": str(getattr(fact, "type", "fact") or "fact"),
                        "text": str(getattr(fact, "text", "")),
                        "context": getattr(fact, "context", None),
                        "tags": list(getattr(fact, "tags", None) or []),
                    }
                )
            for mm in getattr(based_on, "mental_models", None) or []:
                mental_models.append(str(getattr(mm, "text", None) or getattr(mm, "name", mm)))
            for d in getattr(based_on, "directives", None) or []:
                directives.append(str(getattr(d, "content", None) or getattr(d, "name", d)))

        return ReflectionBundle(
            query=query,
            bank_id=bank_id,
            text=str(getattr(res, "text", "") or ""),
            evidence_memories=evidence_memories,
            mental_models=mental_models,
            directives=directives,
        )

    def list_bank_memories(
        self,
        customer: dict[str, Any],
        memory_type: str | None = None,
        search_query: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List stored memory units directly from the customer's Hindsight bank."""
        self.ensure_customer_bank(customer)
        bank_id = customer["hindsight_bank_id"]
        try:
            res = self._client.list_memories(
                bank_id=bank_id,
                type=memory_type,
                search_query=search_query or None,
                limit=limit,
            )
        except Exception as exc:
            raise HindsightServiceError(
                f"Hindsight list_memories() failed for bank '{bank_id}': {exc}"
            ) from exc

        rows: list[dict[str, Any]] = []
        for item in res.items or []:
            rows.append(
                {
                    "id": str(getattr(item, "id", "")),
                    "type": str(getattr(item, "type", "world") or "world"),
                    "text": str(getattr(item, "text", "")),
                    "context": getattr(item, "context", None),
                    "tags": list(getattr(item, "tags", None) or []),
                    "mentioned_at": _format_dt(getattr(item, "mentioned_at", None)),
                    "occurred_start": _format_dt(getattr(item, "occurred_start", None)),
                }
            )
        return rows

    def seed_demo_memories_for_customer(self, customer: dict[str, Any]) -> int:
        """Retain realistic starter memories into Hindsight via real ``retain()`` calls."""
        email = customer["email"].lower()
        seeds_by_email: dict[str, list[dict[str, Any]]] = {
            "priya.nair@finpulse.io": [
                {
                    "content": (
                        "Priya Nair is VP of Engineering at FinPulse Analytics (Enterprise tier). "
                        "Her backend runs Python 3.12 with FastAPI behind Cloudflare Workers. "
                        "She prefers concise, CLI-ready or code-first answers without lengthy pleasantries, "
                        "and strongly dislikes phone calls (always use async ticket/email updates)."
                    ),
                    "context": "Customer profile & communication preferences",
                    "tags": ["preferences", "tech-stack", "enterprise"],
                },
                {
                    "content": (
                        "Previous webhook issue TKT-2001: Priya's HMAC-SHA256 webhook signature "
                        "verification failed after secret rotation because FastAPI parsed JSON before "
                        "checking the signature. Successful solution: verify against raw request.body() "
                        "bytes and keep the secondary secret active during a 24-hour overlap window."
                    ),
                    "context": "Resolved webhook issue TKT-2001",
                    "tags": ["resolved", "successful-solution", "api-webhooks"],
                },
                {
                    "content": (
                        "Billing preference for FinPulse Analytics: all monthly PDF invoices must "
                        "include their corporate GSTIN tax ID 29AABCF1234D1Z5 and be CC'd to "
                        "ap@finpulse.io."
                    ),
                    "context": "Billing preferences from TKT-2002",
                    "tags": ["billing", "preferences", "resolved"],
                },
            ],
            "mvance@cloudforge.dev": [
                {
                    "content": (
                        "Marcus Vance is a DevOps Lead at CloudForge Systems (Pro tier) in US-Pacific "
                        "timezone. Their identity provider is Okta SAML 2.0 and they deploy on AWS EKS "
                        "with Terraform. He appreciates step-by-step troubleshooting checklists."
                    ),
                    "context": "Customer environment & communication preferences",
                    "tags": ["preferences", "tech-stack", "authentication"],
                },
                {
                    "content": (
                        "Previous SSO failure TKT-2003: SAML assertions were rejected because Okta had "
                        "clock skew > 120s and sent username instead of emailAddress as NameID. "
                        "Successful solution: set Okta NameID format to EmailAddress and enable 180s "
                        "SAML clock skew tolerance."
                    ),
                    "context": "Resolved SSO issue TKT-2003",
                    "tags": ["resolved", "successful-solution", "authentication"],
                },
            ],
            "elena@novahealth.org": [
                {
                    "content": (
                        "Elena Rostova is Compliance Director at NovaHealth Clinics (Enterprise tier). "
                        "All workloads are strictly pinned to eu-central-1 under an executed HIPAA BAA "
                        "and GDPR DPA. Never suggest US-region endpoints or disabling audit logging."
                    ),
                    "context": "Compliance constraints & preferences",
                    "tags": ["compliance", "preferences", "enterprise"],
                },
                {
                    "content": (
                        "Previous setup TKT-2004: Configured eu-central-1 residency and verified "
                        "audit-log export to NovaHealth's encrypted S3 bucket. Successful solution: "
                        "use regional endpoint api.eu.supportmind.example and KMS customer-managed keys."
                    ),
                    "context": "Resolved compliance setup TKT-2004",
                    "tags": ["resolved", "successful-solution", "compliance"],
                },
            ],
            "rohan.kulkarni@paygrid.in": [
                {
                    "content": (
                        "Rohan Kulkarni is Head of Finance Ops at PayGrid Commerce (Enterprise tier). "
                        "He prefers asynchronous email invoice receipts (finance-ops@paygrid.in) over "
                        "phone callbacks, and settles urgent enterprise upgrades via wire/ACH fallback "
                        "if corporate card 3DS fails."
                    ),
                    "context": "Billing preferences & payment profile",
                    "tags": ["billing", "preferences", "payment"],
                },
            ],
        }

        items = seeds_by_email.get(email)
        if not items:
            items = [
                {
                    "content": (
                        f"{customer['name']} ({customer.get('company') or 'Customer'}) is on the "
                        f"{customer.get('plan_tier') or 'Pro'} plan and prefers clear, actionable "
                        "support steps."
                    ),
                    "context": "Initial customer profile",
                    "tags": ["preferences"],
                }
            ]

        retained_count = 0
        for idx, item in enumerate(items, start=1):
            self.retain_fact(
                customer=customer,
                content=item["content"],
                context=item["context"],
                tags=item["tags"],
                document_id=f"seed-{customer['customer_code'].lower()}-{idx}",
            )
            retained_count += 1
        return retained_count
