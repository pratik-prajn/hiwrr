"""PII protection occurs before routing, external model calls, or logging.

Regex is a dependency-free, modest-coverage default. Presidio is an opt-in
stronger detector, not a guarantee of complete de-identification.
"""
import re

_PATTERNS = [
    (re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.I), "[EMAIL]"),
    (re.compile(r"(?<!\w)(?:\+91[\s-]?)?[6-9]\d{9}(?!\w)"), "[PHONE]"),
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[CARD_OR_ACCOUNT_NUMBER]"),
    (re.compile(r"(?i)\b(?:otp|cvv|password|api[_-]?key|secret)\s*(?:is|=|:)\s*[^\s,.;]+"), "[SECRET]"),
]


def redact_regex(text: str) -> tuple[str, bool]:
    clean = text
    for pattern, replacement in _PATTERNS:
        clean = pattern.sub(replacement, clean)
    return clean, clean != text


class PiiRedactor:
    def __init__(self, mode: str = "regex") -> None:
        self.mode = mode
        self.analyzer = None
        self.anonymizer = None
        if mode == "presidio":
            try:
                from presidio_analyzer import AnalyzerEngine
                from presidio_anonymizer import AnonymizerEngine
                self.analyzer = AnalyzerEngine()
                self.anonymizer = AnonymizerEngine()
            except Exception as exc:
                raise RuntimeError("Presidio mode requires .[privacy] and spaCy en_core_web_sm") from exc

    def redact(self, text: str) -> tuple[str, bool]:
        clean, changed = redact_regex(text)
        if self.analyzer is not None and self.anonymizer is not None:
            results = self.analyzer.analyze(
                text=clean,
                language="en",
                entities=["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD", "IBAN_CODE"],
            )
            if results:
                new_text = self.anonymizer.anonymize(text=clean, analyzer_results=results).text
                changed = changed or new_text != clean
                clean = new_text
        return clean, changed
