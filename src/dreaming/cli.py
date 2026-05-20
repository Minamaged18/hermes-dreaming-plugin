"""CLI commands for the Dreaming plugin.

Registers `hermes dream` subcommands:
  run     — Trigger a dreaming cycle immediately
  status  — Show current dreaming state
  diary   — Show the Dream Diary
  enable  — Enable dreaming in config
  disable — Disable dreaming in config
"""

import argparse
import json
import logging
from pathlib import Path

from hermes_constants import get_hermes_home

from .config import DreamingConfig
from .engine import DreamingEngine

logger = logging.getLogger(__name__)


def _get_config(hermes_home: Path) -> DreamingConfig:
    """Load dreaming config from hermes config."""
    from hermes_cli.config import cfg_get
    raw = cfg_get("plugins.entries.dreaming.config", {})
    if isinstance(raw, dict):
        return DreamingConfig.from_dict(raw)
    return DreamingConfig()


def cmd_run(args):
    """Run a dreaming cycle."""
    hermes_home = Path(get_hermes_home())
    config = _get_config(hermes_home)

    if args.force:
        config.enabled = True

    engine = DreamingEngine(hermes_home, config)
    result = engine.run(force=args.force)

    if result["timestamp"]:
        print(f"🌙 Dreaming cycle complete at {result['timestamp']}")
        print(f"   Candidates: {len(result['candidates'])}")
        print(f"   Promoted:   {len(result['promoted'])}")
        if result["promoted"]:
            for p in result["promoted"]:
                print(f"   ✅ {p['content']} (score: {p['score']:.2f})")
    else:
        print("🌙 Dreaming cycle skipped (disabled or user active)")


def cmd_status(args):
    """Show dreaming status."""
    hermes_home = Path(get_hermes_home())
    config = _get_config(hermes_home)

    print("🌙 Dreaming Status")
    print(f"   Enabled:    {config.enabled}")
    print(f"   Schedule:   {config.frequency}")
    print(f"   Quiet mins: {config.quiet_minutes}")
    print(f"   Threshold:  {config.promotion_threshold}")
    print(f"   Lookback:   {config.lookback_days} days")

    diary_path = Path(config.dream_diary_path) if config.dream_diary_path else hermes_home / "DREAMS.md"
    if diary_path.exists():
        lines = diary_path.read_text(encoding="utf-8").strip().split("\n")
        entries = [l for l in lines if l.startswith("## Dream Entry")]
        print(f"   Diary:      {len(entries)} entries in {diary_path}")
    else:
        print(f"   Diary:      no entries yet ({diary_path})")


def cmd_diary(args):
    """Show the Dream Diary."""
    hermes_home = Path(get_hermes_home())
    config = _get_config(hermes_home)
    diary_path = Path(config.dream_diary_path) if config.dream_diary_path else hermes_home / "DREAMS.md"

    if not diary_path.exists():
        print("No Dream Diary found. Run 'hermes dream run' first.")
        return

    content = diary_path.read_text(encoding="utf-8")
    if args.last:
        entries = content.split("## Dream Entry")
        if len(entries) > 1:
            print("## Dream Entry" + entries[-1])
        else:
            print("No entries yet.")
    else:
        print(content)


def cmd_enable(args):
    """Enable dreaming in config."""
    from hermes_cli.config import set_config_value
    set_config_value("plugins.entries.dreaming.config.enabled", True)
    print("🌙 Dreaming enabled. Run 'hermes dream run' to start.")


def cmd_disable(args):
    """Disable dreaming in config."""
    from hermes_cli.config import set_config_value
    set_config_value("plugins.entries.dreaming.config.enabled", False)
    print("🌙 Dreaming disabled.")


def register_cli(subparser):
    """Register dreaming CLI subcommands."""
    dream_parser = subparser.add_parser("dream", help="Dreaming — background memory consolidation")
    dream_sub = dream_parser.add_subparsers(dest="dream_command")

    # run
    run_parser = dream_sub.add_parser("run", help="Run a dreaming cycle")
    run_parser.add_argument("--force", action="store_true", help="Force run even if disabled")
    run_parser.set_defaults(func=cmd_run)

    # status
    status_parser = dream_sub.add_parser("status", help="Show dreaming status")
    status_parser.set_defaults(func=cmd_status)

    # diary
    diary_parser = dream_sub.add_parser("diary", help="Show Dream Diary")
    diary_parser.add_argument("--last", action="store_true", help="Show only the last entry")
    diary_parser.set_defaults(func=cmd_diary)

    # enable
    enable_parser = dream_sub.add_parser("enable", help="Enable dreaming")
    enable_parser.set_defaults(func=cmd_enable)

    # disable
    disable_parser = dream_sub.add_parser("disable", help="Disable dreaming")
    disable_parser.set_defaults(func=cmd_disable)
