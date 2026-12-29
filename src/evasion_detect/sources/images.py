from datetime import datetime

from ..core.scoring import Signal
from .annotations import summarise
from .histories import IMAGES, HistoryError

POINTS = {"full_swap": 30, "post_approval_add": 25, "primary_swap": 20, "unmeasured_swap": 10}
DIFFERENT_PICTURE = 0.3
SAME_PICTURE = 0.8  # retouched, sharper or cropped


class ImageSource:
    """Changes to the listing's pictures. "similarity" runs from 0 (unrelated) to 1 (the same)."""

    name = IMAGES

    def __init__(self, histories) -> None:
        self.histories = histories

    async def gather(self, product_id: str, cutoff: datetime) -> Signal:
        changes = await self.histories.fetch(self.name, product_id, cutoff)
        suspicious = self._find_suspicious_changes(changes)
        summary = summarise(suspicious) if suspicious else "No suspicious image swaps"
        if not changes:
            summary = "No image changes"
        return Signal(
            source=self.name,
            raw_score=self._score_changes(suspicious),
            count=len(suspicious),
            summary=summary,
            events=suspicious,
        )

    def _find_suspicious_changes(self, changes: list[dict]) -> list[dict]:
        found = [{**c, "pattern": self._pattern(c)} for c in changes]
        return [c for c in found if c["pattern"]]

    def _pattern(self, change: dict) -> str | None:
        if change.get("type") == "added":
            return "post_approval_add" if change.get("post_approval") is True else None
        if change.get("type") != "replaced":
            return None
        similarity = change.get("similarity")
        if similarity is None:
            return "unmeasured_swap"  # nobody compared them, so don't call it harmless
        if isinstance(similarity, bool) or not isinstance(similarity, (int, float)):
            raise HistoryError(f"similarity {str(similarity)[:40]!r} is not a number")
        if similarity < DIFFERENT_PICTURE:
            return "full_swap"
        if change.get("slot") == 0 and similarity < SAME_PICTURE:
            return "primary_swap"
        return None

    def _score_changes(self, suspicious: list[dict]) -> float:
        return float(min(100, sum(POINTS[s["pattern"]] for s in suspicious)))
