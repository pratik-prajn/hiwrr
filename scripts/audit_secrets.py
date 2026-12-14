"""Lightweight tracked-file key audit; supplement with Gitleaks in CI."""
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
try:
    paths = subprocess.check_output(["git", "ls-files"], cwd=root, text=True).splitlines()
except (FileNotFoundError, subprocess.CalledProcessError):
    paths = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]

rules = [
    re.compile(rb"(?im)^(?:OPENAI_API_KEY|LANGSMITH_API_KEY)\s*=\s*[\w\-]{10,}\s*$"),
    re.compile(rb"sk-(?:proj-)?[A-Za-z0-9_\-]{20,}"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]
issues = []
for rel in paths:
    file = root / rel
    if not file.is_file() or file.stat().st_size > 2_000_000 or file.suffix.lower() in {".png", ".jpg", ".gif", ".pptx", ".pdf", ".zip"}:
        continue
    content = file.read_bytes()
    for rule in rules:
        if rule.search(content):
            issues.append((rel, rule.pattern[:24].decode(errors="replace")))
if issues:
    print("Potential tracked secret(s) found in:", issues)
    sys.exit(1)
print(f"Basic secret scan: no matching credential patterns across {len(paths)} tracked/working files")
