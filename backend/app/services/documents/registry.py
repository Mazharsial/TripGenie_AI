"""Config-driven registry for supported traveller document types."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _registry() -> dict:
    path = Path(__file__).with_name("registry.json")
    return json.loads(path.read_text(encoding="utf-8"))


def all_documents() -> dict[str, dict]:
    """Return the canonical document configuration keyed by document type."""
    return _registry()["documents"]


def resolve_type(doc_type: str) -> str | None:
    value = (doc_type or "").strip().casefold()
    for canonical, config in all_documents().items():
        if value == canonical.casefold() or value in {
            alias.casefold() for alias in config.get("aliases", [])
        }:
            return canonical
    return None


def get_document(doc_type: str) -> dict | None:
    canonical = resolve_type(doc_type)
    return all_documents().get(canonical) if canonical else None


def rule_metadata(doc_type: str) -> list[dict]:
    config = get_document(doc_type)
    return list(config.get("rules", [])) if config else []
