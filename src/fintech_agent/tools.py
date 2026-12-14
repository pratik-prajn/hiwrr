"""Allowlisted READ-ONLY tools, using synthetic records only."""
import json
import re
from .config import ROOT
from .knowledge import KnowledgeBase
from .schemas import ToolCall


class DemoTools:
    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.txns = json.loads((ROOT / "data" / "synthetic_transactions.json").read_text())
        self.cards = json.loads((ROOT / "data" / "synthetic_cards.json").read_text())

    def search_policy(self, route: str, message: str) -> tuple[dict, ToolCall]:
        article = self.kb.search(route, message)
        return article, ToolCall(name="search_policy", success=True, detail=f"policy {article['id']}")

    def lookup_demo_transaction(self, message: str, customer_id: str | None) -> tuple[dict | None, ToolCall]:
        match = re.search(r"\bTXN-\d{4}\b", message, re.I)
        txn_id = match.group(0).upper() if match else "none"
        item = self.txns.get(txn_id)
        # No real identities: fictional demo IDs only. Unknown IDs reveal nothing.
        allowed = bool(item and customer_id and item["customer_id"] == customer_id)
        return (dict(item, id=txn_id) if allowed else None), ToolCall(
            name="lookup_demo_transaction", success=allowed,
            detail=f"{txn_id}: {'synthetic match' if allowed else 'not found or demo id mismatch'}",
        )

    def lookup_demo_card(self, customer_id: str | None) -> tuple[dict | None, ToolCall]:
        item = self.cards.get(customer_id or "")
        return item, ToolCall(
            name="lookup_demo_card", success=bool(item),
            detail="synthetic card only" if item else "demo customer id missing or unknown",
        )
