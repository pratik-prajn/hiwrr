# Security and Privacy Notes

**Scope:** This repository is a pedagogical system, not a financial product. Every transaction, customer and card in `data/` is fictional. Do not type or import real account details, credentials, KYC records or financial identifiers. The app has no real banking authentication.

## Implemented controls

- `.env` and other secret-like files are ignored; `.env.example` contains only variable names and harmless examples.
- Pydantic rejects oversized prompts, unrecognized request fields and non-demo customer IDs.
- Input PII regex removes email addresses, Indian mobile-style numbers, 13–19 digit card/account-like numbers and explicitly labeled secrets before tool, LLM and trace calls. Optional Microsoft Presidio provides further entity-based detection with explicit setup.
- Safety supervisor refuses transfer execution, secrets exfiltration, account security bypass and instruction override attempts; refused/out-of-scope requests must issue **no tools**.
- No write-capable banking tools exist, only fake-record lookup and a local curated policy tool.
- Citation IDs checked against a known allowlist; offline answer and policies are versioned.
- Only sanitized 140-character prompt previews are written to local JSONL. Logs are created mode `0600` on POSIX systems (existing file modes are not changed). No raw API keys are logged.
- Optional OpenAI calls set `store=False` and send only post-redaction content. This does not remove all risks or replace a data processing agreement.
- Network failures use bounded retries and safe degraded responses. Unexpected application exceptions are allowed to surface rather than silently misrepresented as success.

## Remaining risks

- Redaction misses some entities and regex may over-redact; never treat it as DLP certification. Even Presidio acknowledges imperfect recall.
- The optional LLM can paraphrase incorrectly despite approved evidence. We validate source IDs and JSON shape, **not mathematical proof of answer entailment**.
- Demo IDs are not security credentials. The fictional record lookup cannot be adapted for actual user data without a real authorization layer.
- Log retention is manual, no encryption at rest or TLS is provisioned by this code, and browser access is not authenticated. Bind the service behind a reverse proxy/security layer before any public networking; never expose the demo to untrusted internet traffic with sensitive input.
- Regex/refusal patterns are bounded. Adversarial language can evade them; run external adversarial testing before any extension.
- Local file writing uses a process-level lock; multi-worker deployment needs centralized storage.

## Secrets review

Before pushing: `python scripts/audit_secrets.py` and optionally use an independently maintained scanner such as Gitleaks against `git log` history. Never commit `.env` or private keys. An empty `.env.example` key is not a real credential. **Do not print or paste keys in training sessions or screen shares.**

## Reporting a security issue

This is a self-contained sample. Review a new vulnerability privately with the repo owner; do not test against any real customer's bank or third-party production system.
