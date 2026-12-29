from datetime import datetime
from statistics import mean, median

from ..core.scoring import Signal
from .histories import ACTIVITY

SMALLEST_RISE = 3  # going from 1 change a month to 2 is not a burst


class AnomalySource:
    """Whether the latest period had far more changes than usual for this listing."""

    name = "anomaly"

    def __init__(self, histories) -> None:
        self.histories = histories

    async def gather(self, product_id: str, cutoff: datetime) -> Signal:
        history = await self.histories.fetch(ACTIVITY, product_id, cutoff)
        score, summary = self._compute_anomaly_score(history)
        return Signal(source=self.name, raw_score=score, count=int(score >= 50), summary=summary)

    def _compute_anomaly_score(self, history: list[dict]) -> tuple[float, str]:
        """0 to 100, by how many typical deviations the last period is above the median.

        The median is used because one earlier burst would drag an average up and hide the next.
        """
        counts = [h["count"] for h in history if isinstance(h.get("count"), (int, float))]
        if len(counts) < 4:
            return 0.0, "Insufficient baseline (need 4+ periods)"

        *baseline, current = counts
        usual = median(baseline)
        rise = current - usual
        if rise == 0:
            return 0.0, "No deviation from baseline"
        if rise < SMALLEST_RISE:
            return 0.0, f"Normal variance (current: {current}, baseline: ~{usual:.0f})"

        # 0.6745 and 0.7979 make each of these comparable to a standard deviation.
        mad = median(abs(c - usual) for c in baseline)
        spread = mad / 0.6745 if mad else mean(abs(c - usual) for c in baseline) / 0.7979
        if not spread:
            score = min(100.0, rise / max(usual, 1) * 100)
            return score, f"Spike from a flat baseline ({usual:.0f} → {current})"

        z = rise / spread
        score = min(100.0, z / 3.5 * 100)  # 3.5 is the usual cut-off for "unusual"
        if z > 3.5:
            return score, f"Significant spike ({current} vs baseline ~{usual:.0f})"
        if z > 2.0:
            return score, f"Moderate deviation ({current} vs baseline ~{usual:.0f})"
        return score, f"Normal variance (current: {current}, baseline: ~{usual:.0f})"
