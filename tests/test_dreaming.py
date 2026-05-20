"""Tests for the Dreaming plugin.

Run with: pytest tests/ -v
"""

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from src.dreaming.config import DreamingConfig
from src.dreaming.engine import (
    DreamingEngine,
    light_sleep,
    rem_sleep,
    deep_sleep,
    _score_candidate,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_home(tmp_path):
    """Create a temporary hermes home directory."""
    home = tmp_path / "hermes"
    home.mkdir()
    sessions = home / "sessions"
    sessions.mkdir()
    return home


@pytest.fixture
def config():
    """Default test config."""
    return DreamingConfig(
        enabled=True,
        quiet_minutes=0,  # Don't skip for activity in tests
        promotion_threshold=0.5,
        min_recall_count=2,
        lookback_days=7,
    )


@pytest.fixture
def engine(tmp_home, config):
    """DreamingEngine instance."""
    return DreamingEngine(tmp_home, config)


# ---------------------------------------------------------------------------
# Config tests
# ---------------------------------------------------------------------------

class TestDreamingConfig:
    def test_defaults(self):
        config = DreamingConfig()
        assert config.enabled is False
        assert config.frequency == "0 3 * * *"
        assert config.quiet_minutes == 60
        assert config.promotion_threshold == 0.6

    def test_from_dict(self):
        data = {"enabled": True, "quiet_minutes": 30, "invalid_field": "ignored"}
        config = DreamingConfig.from_dict(data)
        assert config.enabled is True
        assert config.quiet_minutes == 30

    def test_validate_valid(self):
        config = DreamingConfig()
        assert config.validate() == []

    def test_validate_invalid_threshold(self):
        config = DreamingConfig(promotion_threshold=1.5)
        errors = config.validate()
        assert any("promotion_threshold" in e for e in errors)

    def test_validate_invalid_weights(self):
        config = DreamingConfig(weight_relevance=0.5, weight_frequency=0.5)
        errors = config.validate()
        assert any("weights" in e.lower() or "sum" in e.lower() for e in errors)


# ---------------------------------------------------------------------------
# Light Sleep tests
# ---------------------------------------------------------------------------

class TestLightSleep:
    def test_no_sessions(self, tmp_home, config):
        candidates = light_sleep(tmp_home, config)
        assert candidates == []

    def test_with_sessions(self, tmp_home, config):
        # Create a mock session store
        self._create_mock_sessions(tmp_home, [
            {"session_id": "s1", "title": "Working on AUREX project", "created_at": "2026-05-20T10:00:00+00:00"},
            {"session_id": "s2", "title": "Working on AUREX project", "created_at": "2026-05-19T10:00:00+00:00"},
            {"session_id": "s3", "title": "Reddit marketing research", "created_at": "2026-05-18T10:00:00+00:00"},
        ])
        candidates = light_sleep(tmp_home, config)
        assert len(candidates) >= 1
        # AUREX should appear with frequency 2
        aurex = [c for c in candidates if "aurex" in c["content"].lower()]
        assert len(aurex) == 1
        assert aurex[0]["frequency"] == 2

    def _create_mock_sessions(self, home, sessions):
        """Create a mock SQLite session store."""
        import sqlite3
        db_path = home / "sessions" / "sessions.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS sessions "
            "(session_id TEXT PRIMARY KEY, title TEXT, created_at TEXT)"
        )
        for s in sessions:
            conn.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?, ?, ?)",
                (s["session_id"], s["title"], s["created_at"]),
            )
        conn.commit()
        conn.close()


# ---------------------------------------------------------------------------
# REM Sleep tests
# ---------------------------------------------------------------------------

class TestRemSleep:
    def test_no_candidates(self, tmp_home, config):
        entry = rem_sleep(tmp_home, [], config)
        assert entry == ""

    def test_with_candidates(self, tmp_home, config):
        candidates = [
            {"content": "Working on AUREX", "frequency": 3, "source_session": "s1",
             "first_seen": "2026-05-18T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"},
        ]
        entry = rem_sleep(tmp_home, candidates, config)
        assert "AUREX" in entry
        assert "Dream Entry" in entry

        # Check diary file was created
        diary_path = tmp_home / "DREAMS.md"
        assert diary_path.exists()


# ---------------------------------------------------------------------------
# Deep Sleep tests
# ---------------------------------------------------------------------------

class TestDeepSleep:
    def test_no_candidates(self, tmp_home, config):
        promoted = deep_sleep(tmp_home, [], config)
        assert promoted == []

    def test_promotes_high_scoring(self, tmp_home, config):
        candidates = [
            {"content": "Important user preference about coding style and project architecture decisions", "frequency": 5,
             "source_session": "s1", "first_seen": "2026-05-18T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"},
        ]
        promoted = deep_sleep(tmp_home, candidates, config)
        assert len(promoted) >= 1
        assert promoted[0]["score"] >= config.promotion_threshold

    def test_skips_low_scoring(self, tmp_home, config):
        candidates = [
            {"content": "Hi", "frequency": 1, "source_session": "s1",
             "first_seen": "2026-05-20T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"},
        ]
        promoted = deep_sleep(tmp_home, candidates, config)
        assert len(promoted) == 0

    def test_skips_duplicates(self, tmp_home, config):
        # Write existing memory
        memory_path = tmp_home / "MEMORY.md"
        memory_path.write_text("# MEMORY\n- Existing memory about AUREX project\n", encoding="utf-8")

        candidates = [
            {"content": "Existing memory about AUREX project", "frequency": 3,
             "source_session": "s1", "first_seen": "2026-05-18T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"},
        ]
        promoted = deep_sleep(tmp_home, candidates, config)
        # Should not promote because it's already in MEMORY.md
        assert len(promoted) == 0


# ---------------------------------------------------------------------------
# Scoring tests
# ---------------------------------------------------------------------------

class TestScoring:
    def test_high_frequency_scores_higher(self, config):
        low = {"content": "Test", "frequency": 1, "first_seen": "2026-05-20T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"}
        high = {"content": "Test", "frequency": 5, "first_seen": "2026-05-20T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"}
        low_score = _score_candidate(low, config, "")
        high_score = _score_candidate(high, config, "")
        assert high_score > low_score

    def test_existing_memory_penalized(self, config):
        candidate = {"content": "AUREX project", "frequency": 3, "first_seen": "2026-05-20T10:00:00+00:00", "last_seen": "2026-05-20T10:00:00+00:00"}
        score_without = _score_candidate(candidate, config, "")
        score_with = _score_candidate(candidate, config, "AUREX project is important")
        assert score_without > score_with


# ---------------------------------------------------------------------------
# Engine integration tests
# ---------------------------------------------------------------------------

class TestDreamingEngine:
    def test_disabled_by_default(self, tmp_home):
        config = DreamingConfig(enabled=False)
        engine = DreamingEngine(tmp_home, config)
        result = engine.run()
        assert result["candidates"] == []
        assert result["promoted"] == []

    def test_force_run(self, tmp_home, config):
        config.enabled = False
        engine = DreamingEngine(tmp_home, config)
        result = engine.run(force=True)
        # Should run even though disabled
        assert result["timestamp"] is not None

    def test_full_cycle(self, tmp_home, config):
        # Create mock sessions
        import sqlite3
        db_path = tmp_home / "sessions" / "sessions.db"
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS sessions "
            "(session_id TEXT PRIMARY KEY, title TEXT, created_at TEXT)"
        )
        conn.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)",
            ("s1", "AUREX language learning platform development", "2026-05-20T10:00:00+00:00"),
        )
        conn.execute(
            "INSERT INTO sessions VALUES (?, ?, ?)",
            ("s2", "AUREX language learning platform development", "2026-05-19T10:00:00+00:00"),
        )
        conn.commit()
        conn.close()

        engine = DreamingEngine(tmp_home, config)
        result = engine.run(force=True)

        assert result["timestamp"] is not None
        assert len(result["candidates"]) >= 1
        # Check diary was created
        assert (tmp_home / "DREAMS.md").exists()
