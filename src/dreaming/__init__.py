"""
Dreaming Plugin — Automatic Background Memory Consolidation for Hermes Agent.

This plugin implements a 3-phase memory consolidation cycle inspired by
biological sleep cycles. It runs during quiet hours and consolidates
short-term conversation memories into long-term memory.

Phases:
  1. Light Sleep — Scan recent sessions, deduplicate, stage candidates
  2. REM Sleep — Extract themes, produce Dream Diary narrative
  3. Deep Sleep — Score candidates, promote to MEMORY.md

Usage:
  Install into ~/.hermes/plugins/dreaming/
  Enable in config: plugins.entries.dreaming.config.enabled = true
  CLI: hermes dream run, hermes dream status, hermes dream diary

See README.md for full documentation.
"""

__version__ = "1.0.0"

from .engine import DreamingEngine
from .config import DreamingConfig

__all__ = ["DreamingEngine", "DreamingConfig"]
