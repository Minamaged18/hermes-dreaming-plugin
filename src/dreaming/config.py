"""Dreaming plugin configuration schema."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class DreamingConfig:
    """Configuration for the Dreaming plugin.

    All values have sensible defaults. Users only need to set what they want
    to override.
    """

    enabled: bool = False
    """Opt-in: disabled by default. Users must explicitly enable."""

    frequency: str = "0 3 * * *"
    """Cron schedule. Default: 3 AM daily."""

    quiet_minutes: int = 60
    """Skip consolidation if user was active within N minutes."""

    max_candidates: int = 50
    """Max candidate memories per cycle."""

    promotion_threshold: float = 0.6
    """Minimum score (0-1) to promote a candidate to MEMORY.md."""

    min_recall_count: int = 2
    """Minimum frequency for a candidate to be promoted."""

    lookback_days: int = 7
    """How many days of past sessions to scan."""

    dream_diary_path: Optional[str] = None
    """Path to Dream Diary file. None = ~/.hermes/DREAMS.md."""

    # Scoring weights (must sum to 1.0)
    weight_relevance: float = 0.30
    weight_frequency: float = 0.24
    weight_diversity: float = 0.15
    weight_recency: float = 0.15
    weight_consolidation: float = 0.10
    weight_richness: float = 0.06

    @classmethod
    def from_dict(cls, data: dict) -> "DreamingConfig":
        """Create config from a dictionary (e.g., from config.yaml)."""
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    def validate(self) -> list[str]:
        """Validate config values. Returns list of error messages."""
        errors = []
        if self.quiet_minutes < 0:
            errors.append("quiet_minutes must be >= 0")
        if self.max_candidates < 1:
            errors.append("max_candidates must be >= 1")
        if not 0.0 <= self.promotion_threshold <= 1.0:
            errors.append("promotion_threshold must be between 0 and 1")
        if self.lookback_days < 1:
            errors.append("lookback_days must be >= 1")
        weights = [
            self.weight_relevance, self.weight_frequency,
            self.weight_diversity, self.weight_recency,
            self.weight_consolidation, self.weight_richness,
        ]
        if abs(sum(weights) - 1.0) > 0.01:
            errors.append(f"Scoring weights must sum to 1.0, got {sum(weights):.2f}")
        return errors
