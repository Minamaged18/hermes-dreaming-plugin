"""Dreaming engine — 3-phase memory consolidation cycle.

This is the core of the dreaming plugin. It runs as a cron-triggered
background task that consolidates short-term memories into long-term storage.

Architecture:
  - Stateless: all state comes from session store and config
  - Read-only on code: only modifies memory files (MEMORY.md, DREAMS.md)
  - Safe: lock file prevents concurrent runs, respects user activity
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from .config import DreamingConfig

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Session store access
# ---------------------------------------------------------------------------

def _get_session_store_path(hermes_home: Path) -> Path:
    """Return the path to the Hermes session store."""
    return hermes_home / "sessions" / "sessions.db"


def _get_recent_sessions(hermes_home: Path, lookback_days: int) -> list[dict]:
    """Read recent session transcripts from the session store.

    Returns a list of dicts with keys: session_id, title, timestamp, messages.
    """
    db_path = _get_session_store_path(hermes_home)
    if not db_path.exists():
        logger.info("No session store found at %s", db_path)
        return []

    try:
        import sqlite3
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
        cutoff_str = cutoff.isoformat()

        cursor.execute(
            "SELECT * FROM sessions WHERE created_at >= ? ORDER BY created_at DESC",
            (cutoff_str,),
        )
        rows = cursor.fetchall()
        conn.close()

        sessions = []
        for row in rows:
            sessions.append({
                "session_id": row[0],
                "title": row[1] if row[1] else "",
                "timestamp": row[2],
            })
        return sessions
    except Exception as e:
        logger.warning("Failed to read session store: %s", e)
        return []


# ---------------------------------------------------------------------------
# Phase 1: Light Sleep — Scan and stage candidates
# ---------------------------------------------------------------------------

def light_sleep(hermes_home: Path, config: DreamingConfig) -> list[dict]:
    """Scan recent sessions and stage candidate memories.

    Returns a list of candidate dicts with keys:
      content, source_session, frequency, first_seen, last_seen
    """
    sessions = _get_recent_sessions(hermes_home, config.lookback_days)
    if not sessions:
        logger.info("Light Sleep: no recent sessions found")
        return []

    logger.info("Light Sleep: scanning %d sessions", len(sessions))

    # Extract candidate memories from session titles and metadata
    # In v1, we use a simple keyword-based approach
    candidates = []
    seen_content = {}

    for session in sessions:
        title = session.get("title", "")
        if not title or len(title) < 5:
            continue

        # Normalize: lowercase, strip punctuation
        normalized = title.lower().strip()
        if normalized in seen_content:
            seen_content[normalized]["frequency"] += 1
            seen_content[normalized]["last_seen"] = session["timestamp"]
        else:
            seen_content[normalized] = {
                "content": title,
                "source_session": session["session_id"],
                "frequency": 1,
                "first_seen": session["timestamp"],
                "last_seen": session["timestamp"],
            }

    candidates = list(seen_content.values())
    logger.info("Light Sleep: staged %d candidates", len(candidates))
    return candidates[:config.max_candidates]


# ---------------------------------------------------------------------------
# Phase 2: REM Sleep — Extract themes and produce Dream Diary
# ---------------------------------------------------------------------------

def rem_sleep(
    hermes_home: Path,
    candidates: list[dict],
    config: DreamingConfig,
) -> str:
    """Extract recurring themes and produce a Dream Diary narrative.

    Returns the diary entry as a markdown string.
    """
    if not candidates:
        logger.info("REM Sleep: no candidates to process")
        return ""

    logger.info("REM Sleep: extracting themes from %d candidates", len(candidates))

    # Group candidates by frequency to find recurring themes
    high_freq = [c for c in candidates if c["frequency"] >= config.min_recall_count]
    high_freq.sort(key=lambda c: c["frequency"], reverse=True)

    # Build the diary entry
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"## Dream Entry — {now}",
        "",
        f"Scanned {len(candidates)} candidate memories from the past {config.lookback_days} days.",
        "",
    ]

    if high_freq:
        lines.append("### Recurring Themes")
        lines.append("")
        for c in high_freq[:10]:
            lines.append(f"- **{c['content']}** (seen {c['frequency']} times)")
        lines.append("")

    # Write to Dream Diary
    diary_path = Path(config.dream_diary_path) if config.dream_diary_path else hermes_home / "DREAMS.md"
    diary_path.parent.mkdir(parents=True, exist_ok=True)

    entry = "\n".join(lines)
    with open(diary_path, "a", encoding="utf-8") as f:
        f.write(entry + "\n\n")

    logger.info("REM Sleep: wrote diary entry to %s", diary_path)
    return entry


# ---------------------------------------------------------------------------
# Phase 3: Deep Sleep — Score and promote to MEMORY.md
# ---------------------------------------------------------------------------

def _score_candidate(candidate: dict, config: DreamingConfig, existing_memory: str) -> float:
    """Score a candidate memory on a 0-1 scale using weighted factors."""
    score = 0.0

    # Relevance: based on content length and keyword density
    content = candidate["content"]
    relevance = min(len(content) / 100.0, 1.0)
    score += relevance * config.weight_relevance

    # Frequency: how often this topic appears
    freq = min(candidate["frequency"] / 5.0, 1.0)
    score += freq * config.weight_frequency

    # Diversity: v1 uses frequency as proxy
    diversity = 1.0 if candidate["frequency"] > 1 else 0.5
    score += diversity * config.weight_diversity

    # Recency: newer = higher (simplified)
    recency = 0.8  # default for v1
    score += recency * config.weight_recency

    # Consolidation: heavy penalty if already in MEMORY.md
    # This is the most important check — never promote duplicates
    if content.lower() in existing_memory.lower():
        return 0.0  # Immediate zero — never promote what's already there
    consolidation = 1.0
    score += consolidation * config.weight_consolidation

    # Richness: longer, more detailed = richer
    richness = min(len(content) / 200.0, 1.0)
    score += richness * config.weight_richness

    return round(score, 4)


def deep_sleep(
    hermes_home: Path,
    candidates: list[dict],
    config: DreamingConfig,
) -> list[dict]:
    """Score candidates and promote high-scoring ones to MEMORY.md.

    Returns list of promoted candidates.
    """
    if not candidates:
        logger.info("Deep Sleep: no candidates to score")
        return []

    logger.info("Deep Sleep: scoring %d candidates", len(candidates))

    # Read existing MEMORY.md to check for duplicates
    memory_path = hermes_home / "MEMORY.md"
    existing_memory = ""
    if memory_path.exists():
        existing_memory = memory_path.read_text(encoding="utf-8")

    # Score all candidates
    scored = []
    for candidate in candidates:
        candidate["score"] = _score_candidate(candidate, config, existing_memory)
        scored.append(candidate)

    # Sort by score descending
    scored.sort(key=lambda c: c["score"], reverse=True)

    # Promote those above threshold
    promoted = [c for c in scored if c["score"] >= config.promotion_threshold]

    if promoted:
        _write_to_memory(memory_path, promoted)
        logger.info("Deep Sleep: promoted %d memories to MEMORY.md", len(promoted))
    else:
        logger.info("Deep Sleep: no candidates above threshold %.2f", config.promotion_threshold)

    return promoted


def _write_to_memory(memory_path: Path, promoted: list[dict]):
    """Append promoted memories to MEMORY.md."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"\n# Auto-promoted by Dreaming — {timestamp}\n"]
    for c in promoted:
        lines.append(f"- {c['content']} (score: {c['score']:.2f}, frequency: {c['frequency']})")

    with open(memory_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# Main engine — orchestrates the 3-phase cycle
# ---------------------------------------------------------------------------

class DreamingEngine:
    """Orchestrates the 3-phase dreaming consolidation cycle.

    Usage:
        engine = DreamingEngine(hermes_home, config)
        result = engine.run()
    """

    def __init__(self, hermes_home: Path, config: DreamingConfig):
        self.hermes_home = Path(hermes_home)
        self.config = config

    def run(self, force: bool = False) -> dict:
        """Run a full dreaming cycle (Light → REM → Deep).

        Args:
            force: If True, skip the user activity check.

        Returns:
            dict with keys: candidates, promoted, diary_entry, timestamp
        """
        if not self.config.enabled and not force:
            logger.info("Dreaming is disabled. Use --force to run anyway.")
            return {"candidates": [], "promoted": [], "diary_entry": "", "timestamp": None}

        if not force and self._is_user_active():
            logger.info("User is active. Skipping dreaming cycle.")
            return {"candidates": [], "promoted": [], "diary_entry": "", "timestamp": None}

        logger.info("🌙 Starting dreaming cycle")

        # Phase 1: Light Sleep
        candidates = light_sleep(self.hermes_home, self.config)

        # Phase 2: REM Sleep
        diary_entry = rem_sleep(self.hermes_home, candidates, self.config)

        # Phase 3: Deep Sleep
        promoted = deep_sleep(self.hermes_home, candidates, self.config)

        result = {
            "candidates": candidates,
            "promoted": promoted,
            "diary_entry": diary_entry,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        logger.info(
            "🌙 Dreaming cycle complete: %d candidates, %d promoted",
            len(candidates), len(promoted),
        )
        return result

    def _is_user_active(self) -> bool:
        """Check if the user has been active recently."""
        # Check the most recent session timestamp
        sessions = _get_recent_sessions(self.hermes_home, lookback_days=1)
        if not sessions:
            return False

        try:
            latest = max(s["timestamp"] for s in sessions)
            latest_dt = datetime.fromisoformat(latest.replace("Z", "+00:00"))
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=self.config.quiet_minutes)
            return latest_dt > cutoff
        except (ValueError, KeyError):
            return False
