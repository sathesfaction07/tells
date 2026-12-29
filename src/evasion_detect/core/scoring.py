"""How evidence becomes a score and a level.

Every number here is a judgement, not something learned from data. They are kept in one place so
they can be argued with and changed.
"""

from dataclasses import dataclass, field

# The two main sources add up to 100. A source that finds nothing adds nothing; it never pulls
# the other one's evidence down.
WEIGHTS = {"annotations": 0.60, "images": 0.40}
# Unusual activity proves nothing alone, so it only adds to evidence that is already there.
SUPPORT = {"anomaly": 0.10}

THRESHOLDS = {"high": 70, "medium": 40}
INCOMPLETE = "INCOMPLETE"


@dataclass
class Signal:
    source: str
    raw_score: float  # 0-100
    count: int
    summary: str
    events: list[dict] = field(default_factory=list)  # the dated events behind it


def compute_confidence(signals: list[Signal], timing_points: float = 0.0) -> float:
    """0 to 100. If a source is missing the score is lower than it might be, never higher."""
    main = sum(s.raw_score * WEIGHTS.get(s.source, 0.0) for s in signals)
    if main == 0:
        return 0.0
    support = sum(s.raw_score * SUPPORT.get(s.source, 0.0) for s in signals)
    return round(min(100.0, main + support + timing_points), 1)


def classify_confidence(score: float, missing_sources: list[str] | None = None) -> str:
    if score >= THRESHOLDS["high"]:
        return "HIGH"
    if score >= THRESHOLDS["medium"]:
        return "MEDIUM"
    # A low score means "nothing found" only if everything was looked at.
    return INCOMPLETE if missing_sources else "LOW"
