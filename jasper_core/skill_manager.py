"""Skill Manager — JASPER self-upgrade module.

Stores and retrieves reusable code skills in a local JSON store.
Skills are persisted under /kaggle/working/jasper/skills/.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Base directory for skill storage
SKILLS_DIR = Path("/kaggle/working/jasper/skills")
SKILLS_FILE = SKILLS_DIR / "skills.json"


def _ensure_store() -> None:
    """Ensure the skills directory and file exist."""
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    if not SKILLS_FILE.exists():
        SKILLS_FILE.write_text(json.dumps({}, indent=2), encoding="utf-8")


def _load_store() -> dict[str, Any]:
    """Load the skills store from disk."""
    _ensure_store()
    return json.loads(SKILLS_FILE.read_text(encoding="utf-8"))


def _save_store(data: dict[str, Any]) -> None:
    """Persist the skills store to disk."""
    _ensure_store()
    SKILLS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def save_skill(name: str, code: str, description: str = "") -> dict[str, Any]:
    """Save a named code skill to the store.

    Args:
        name: Unique skill identifier (e.g. "fastapi-hello").
        code: The Python code string for the skill.
        description: Optional human-readable description.

    Returns:
        The stored skill record (including metadata).
    """
    if not name or not name.strip():
        raise ValueError("Skill name must be a non-empty string.")
    if code is None:
        raise ValueError("Skill code must not be None.")

    store = _load_store()
    record: dict[str, Any] = {
        "name": name.strip(),
        "code": code,
        "description": description,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    store[name.strip()] = record
    _save_store(store)
    return record


def list_skills() -> list[str]:
    """Return a sorted list of all saved skill names.

    Returns:
        List of skill name strings (empty list if none exist).
    """
    store = _load_store()
    return sorted(store.keys())


def get_skill(name: str) -> dict[str, Any]:
    """Retrieve a single skill by name.

    Args:
        name: The skill identifier.

    Returns:
        The stored skill record.

    Raises:
        KeyError: If the skill does not exist.
    """
    store = _load_store()
    if name not in store:
        raise KeyError(f"Skill '{name}' not found.")
    return store[name]


def delete_skill(name: str) -> None:
    """Delete a skill by name.

    Args:
        name: The skill identifier.

    Raises:
        KeyError: If the skill does not exist.
    """
    store = _load_store()
    if name not in store:
        raise KeyError(f"Skill '{name}' not found.")
    del store[name]
    _save_store(store)
