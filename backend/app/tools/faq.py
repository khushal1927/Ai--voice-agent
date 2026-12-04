"""Grounded FAQ knowledge-base lookup tool (zero pretraining invention)."""

import json
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FAQ_FILE = PROJECT_ROOT / "data" / "faq.json"


class FAQKnowledgeBase:
    """Deterministic keyword-scored FAQ lookup backed strictly by `data/faq.json`."""

    def __init__(self, faq_path: Path = DEFAULT_FAQ_FILE) -> None:
        self._faq_path = faq_path
        self._entries: list[dict[str, Any]] = self._load(faq_path)

    @staticmethod
    def _load(faq_path: Path) -> list[dict[str, Any]]:
        if not faq_path.exists():
            return []
        with faq_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []

    def reload(self) -> None:
        self._entries = self._load(self._faq_path)

    def lookup(self, query: str) -> dict[str, Any]:
        """Return grounded FAQ answer or `found=False` with `suggest_handoff=True`."""
        cleaned = re.sub(r"[^\w\s-]", " ", query.lower()).strip()
        if not cleaned:
            return {"status": "ok", "found": False, "answer": None, "suggest_handoff": True}

        tokens = set(cleaned.split())
        best_entry: dict[str, Any] | None = None
        best_score = 0

        for entry in self._entries:
            score = 0
            for kw in entry.get("keywords", []):
                kw_lower = kw.lower()
                if " " in kw_lower:
                    if kw_lower in cleaned:
                        score += 3
                elif kw_lower in tokens:
                    score += 2
            if score > best_score:
                best_score = score
                best_entry = entry

        if best_entry is None or best_score < 2:
            return {
                "status": "ok",
                "found": False,
                "answer": None,
                "suggest_handoff": True,
            }

        return {
            "status": "ok",
            "found": True,
            "faq_id": best_entry["id"],
            "category": best_entry["category"],
            "answer": best_entry["answer"],
            "suggest_handoff": False,
        }
