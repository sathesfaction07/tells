from collections import Counter
from datetime import datetime

from ..core.scoring import Signal
from .histories import ANNOTATIONS

POINTS = {"approval_reversal": 50, "team_conflict": 30, "restriction_override": 25}


class AnnotationSource:
    """Decisions people made about the listing: approved, restricted, and so on."""

    name = ANNOTATIONS

    def __init__(self, histories) -> None:
        self.histories = histories

    async def gather(self, product_id: str, cutoff: datetime) -> Signal:
        transitions = await self.histories.fetch(self.name, product_id, cutoff)
        suspicious = self._find_suspicious_transitions(transitions)
        summary = self._build_summary(suspicious) if suspicious else "No suspicious transitions"
        if not transitions:
            summary = "No annotation history"
        return Signal(
            source=self.name,
            raw_score=self._score_transitions(suspicious),
            count=len(suspicious),
            summary=summary,
            events=[{**t, "pattern": t.get("pattern")} for t in self._marked(transitions)],
        )

    def _marked(self, transitions: list[dict]) -> list[dict]:
        """Every transition, with a pattern on the ones that count as evidence."""
        marked, overrides = [], 0
        for t in transitions:
            move = (str(t.get("from_status")).lower(), str(t.get("to_status")).lower())
            t = {**t, "from_status": move[0], "to_status": move[1]}
            if move == ("approved", "restricted"):
                t["pattern"] = "approval_reversal"
            elif move == ("restricted", "approved"):
                # Once is a mistake being put right. Again and again is a pattern.
                overrides += 1
                if overrides > 1:
                    t["pattern"] = "restriction_override"
            elif t.get("conflict") is True:
                t["pattern"] = "team_conflict"
            marked.append(t)
        return marked

    def _find_suspicious_transitions(self, transitions: list[dict]) -> list[dict]:
        return [t for t in self._marked(transitions) if t.get("pattern")]

    def _score_transitions(self, suspicious: list[dict]) -> float:
        # Points for each pattern, never a share of all events: otherwise a long, busy history
        # would hide the one move that matters.
        return float(min(100, sum(POINTS[s["pattern"]] for s in suspicious)))

    def _build_summary(self, suspicious: list[dict]) -> str:
        return summarise(suspicious)


def summarise(suspicious: list[dict]) -> str:
    found = Counter(s["pattern"] for s in suspicious)
    return ", ".join(f"{n}x {pattern.replace('_', ' ')}" for pattern, n in found.items())
