"""Each specialist has its own tool policy and narrow scope."""
from dataclasses import dataclass
from .tools import DemoTools
from .schemas import ToolCall


@dataclass
class SpecialistResult:
    answer: str
    citations: list[str]
    tools: list[ToolCall]


class Specialist:
    def __init__(self, route: str, tools: DemoTools):
        self.route = route
        self.tools = tools

    def handle(self, message: str, customer_id: str | None) -> SpecialistResult:
        article, call = self.tools.search_policy(self.route, message)
        calls = [call]
        citations = [article["id"]]
        text = article["answer"]
        if self.route == "payments" and "TXN-" in message.upper():
            txn, lookup = self.tools.lookup_demo_transaction(message, customer_id)
            calls.append(lookup)
            if txn:
                text = (
                    f"Synthetic demo record {txn['id']}: {txn['status']} for {txn['amount']} "
                    f"at {txn['merchant']} on {txn['when']}. {txn['note']} "
                    "This is fictional demo data, not a bank's live record. " + text
                )
                citations.append("DEMO-" + txn["id"])
            else:
                text = (
                    "I cannot show that transaction: supply its matching synthetic demo customer "
                    "ID (for example demo-1001), or confirm it exists. No live bank data is connected. " + text
                )
        if self.route == "cards" and (
            "my card status" in message.casefold() or "status of my card" in message.casefold()
        ):
            card, lookup = self.tools.lookup_demo_card(customer_id)
            calls.append(lookup)
            if card:
                text = (
                    f"Synthetic {card['card_type']} card ending {card['card_last4']} "
                    f"has status '{card['card_status']}'. This is fictional demo data. " + text
                )
                if customer_id:
                    citations.append("DEMO-CARD-" + customer_id[-4:])
            else:
                text = "Provide a synthetic demo customer ID for a demo card status. " + text
        return SpecialistResult(answer=text, citations=citations, tools=calls)


SPECIALIST_NAMES = {
    "payments": "Payments Specialist",
    "cards": "Card Safety Specialist",
    "identity": "KYC Specialist",
    "account": "Accounts Specialist",
    "faq": "Knowledge Specialist",
    "refusal": "Safety Supervisor",
    "out_of_scope": "Scope Supervisor",
}
