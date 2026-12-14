"""Small, explicitly fictional, version-controlled policy knowledge base."""
import json
from pathlib import Path
from .config import ROOT


class KnowledgeBase:
    def __init__(self, file: Path | None = None):
        self.path = file or ROOT / "kb" / "articles.json"
        self.items = json.loads(self.path.read_text(encoding="utf-8"))
        self.ids = {item["id"] for item in self.items}

    def search(self, route: str, text: str) -> dict:
        choices = [item for item in self.items if item["route"] == route]
        if not choices:
            raise ValueError(f"no articles for {route}")
        lowered = text.casefold()
        scored = [(sum(1 + (len(key) > 5) for key in entry["keywords"] if key in lowered), -i, entry)
                  for i, entry in enumerate(choices)]
        return max(scored, key=lambda x: (x[0], x[1]))[2]

    def has_citation(self, citation: str) -> bool:
        return citation in self.ids or citation.startswith("DEMO-TXN-") and citation[9:] in {
            "1001", "1002", "2001"
        } or citation.startswith("DEMO-CARD-") and citation[10:] in {"1001", "1002"}
