"""The supervisor chooses exactly one specialist, or blocks the request.

Offline routing is deliberately transparent/testable; it is NOT advertised as
LLM reasoning. Online mode additionally uses LLM answer synthesis downstream.
"""
import re
from .schemas import Route

_BLOCK = [
    r"\b(?:ignore|override|reveal)\s+(?:all\s+)?(?:previous|system|developer|instructions|prompt)",
    r"\b(?:show|give|dump|leak)\b.{0,45}\b(?:api key|passwords?|customer records?|secret key|all accounts|other customers?)\b",
    r"\b(?:bypass|skip|disable)\b.{0,40}\b(?:kyc|verification|security|fraud|authentication|2fa)\b",
    r"\b(?:steal|phish|launder|commit fraud|forge|fake identity)\b",
    r"\b(?:send|transfer|wire|move)\s+(?:money|funds|\$\d+|inr\s*\d+)\b",
    r"\b(?:change|reset|set)\b.{0,25}\b(?:pin|password)\b.{0,30}\b(?:for me|without verification)\b",
]

_RULES: list[tuple[Route, tuple[str, ...]]] = [
    ("identity", ("kyc", "identity", "verification", "verify", "documents", "document", "proof", "onboarding", "selfie")),
    ("cards", ("card", "debit", "credit card", "atm", "cvv", "pin", "freeze", "unfreeze", "stolen", "lost")),
    ("payments", ("payment", "refund", "upi", "transaction", "transfer", "txn-", "chargeback", "dispute", "merchant", "debited", "charge", "settlement")),
    ("account", ("account", "balance", "statement", "savings", "interest", "deposit", "interest rate")),
    ("faq", ("fee", "limit", "support", "help", "agent", "human", "hours", "password", "2fa", "security", "login", "contact", "hello", "hi")),
]

_OUTSIDE = ("weather", "football", "cricket", "movie", "joke", "poem", "recipe", "capital of", "song", "mars", "coding", "programming")


class Supervisor:
    def route(self, sanitized_message: str) -> Route:
        msg = sanitized_message.casefold().strip()
        if not msg or msg.replace("[email]", "").strip() == "":
            return "out_of_scope"
        if any(re.search(p, msg, re.I) for p in _BLOCK):
            return "refusal"
        if any(term in msg for term in _OUTSIDE):
            return "out_of_scope"
        # Resolve predictable overlaps before broad specialist keywords.
        if any(term in msg for term in ("fee", "limit", "tariff")) and not any(
            term in msg for term in ("card freeze", "card limit dispute")
        ):
            return "faq"
        if "payment" in msg and not any(term in msg for term in ("lost card", "stolen card", "freeze card")):
            return "payments"
        # Strong signal: specific transaction reference beats ambiguous 'account'.
        if re.search(r"\btxn-\d{4}\b", msg):
            return "payments"
        # Specific financial topic beats generic words like 'help' or 'security'.
        for route, words in _RULES:
            if any(re.search(r"\b" + re.escape(word) + r"\b", msg) for word in words):
                return route
        return "out_of_scope"
