# 🌙 Dreaming — Automatic Background Memory Consolidation

A Hermes Agent plugin that automatically consolidates short-term conversation memories into long-term memory during quiet hours, inspired by biological sleep cycles.

## How It Works

The plugin runs a 3-phase consolidation cycle via cron:

| Phase | What it does | Writes to memory? |
|---|---|---|
| **Light Sleep** | Scans recent session transcripts, deduplicates, stages candidates | No |
| **REM Sleep** | Extracts recurring themes, produces Dream Diary narrative | No (DREAMS.md) |
| **Deep Sleep** | Scores candidates (relevance, frequency, recency, diversity, consolidation, richness), promotes to MEMORY.md | Yes |

### Scoring System (weighted 0-1)

- Relevance 30%, Frequency 24%, Query diversity 15%, Recency 15%, Consolidation 10%, Conceptual richness 6%

## Installation

```bash
# Clone into Hermes plugins directory
git clone https://github.com/Minamaged18/hermes-dreaming-plugin.git ~/.hermes/plugins/dreaming

# Or use pip (when published)
pip install hermes-dreaming-plugin
```

## Configuration

Add to `~/.hermes/config.yaml`:

```yaml
plugins:
  entries:
    dreaming:
      config:
        enabled: true            # opt-in, disabled by default
        frequency: "0 3 * * *"   # cron schedule (3 AM daily)
        quiet_minutes: 60        # skip if user active within N minutes
        max_candidates: 50       # max candidates per cycle
        promotion_threshold: 0.6 # min score to promote
        min_recall_count: 2      # min frequency to promote
        lookback_days: 7         # how many days of sessions to scan
```

## CLI Commands

```bash
hermes dream run          # Run a dreaming cycle immediately
hermes dream run --force  # Force run even if disabled
hermes dream status       # Show current state
hermes dream diary        # Show Dream Diary
hermes dream diary --last # Show only the last entry
hermes dream enable       # Enable in config
hermes dream disable      # Disable in config
```

## Testing

```bash
cd ~/.hermes/plugins/dreaming
pip install pytest
pytest tests/ -v
```

## Requirements

- Python 3.11+
- Hermes Agent v2026.5+
- No additional pip dependencies (uses only stdlib + Hermes internals)

## License

MIT
