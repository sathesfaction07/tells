import asyncio
import logging
from datetime import datetime, timedelta, timezone

from ..sources.annotations import AnnotationSource
from ..sources.anomaly import AnomalySource
from ..sources.histories import ACTIVITY, HistoryError
from ..sources.images import ImageSource
from .reasoning import LLMReasoner
from .scoring import INCOMPLETE, WEIGHTS, Signal, classify_confidence, compute_confidence
from .timing import score_timing

logger = logging.getLogger("evasion_detect")

AT_ONCE = 5
LEVELS = ("HIGH", "MEDIUM", INCOMPLETE, "LOW")  # the order to work through them


class EvasionAnalyzer:
    def __init__(
        self, histories, analysis_days: int = 364, reasoner: LLMReasoner | None = None
    ) -> None:
        self.analysis_days = analysis_days
        self.cutoff = datetime.now(timezone.utc) - timedelta(days=analysis_days)
        self.sources = [AnnotationSource(histories), ImageSource(histories)]
        if ACTIVITY in histories.kinds:
            self.sources.append(AnomalySource(histories))
        self.reasoner = reasoner

    async def analyze(self, product_id: str) -> dict:
        results = await asyncio.gather(
            *(source.gather(product_id, self.cutoff) for source in self.sources),
            return_exceptions=True,
        )
        signals: list[Signal] = []
        failed: dict[str, str] = {}
        for source, result in zip(self.sources, results, strict=True):
            if isinstance(result, HistoryError):
                failed[source.name] = str(result)
                logger.warning(f"{product_id}: {source.name} could not be read: {result}")
            elif isinstance(result, BaseException):
                raise result  # a fault in this program, not in a source
            else:
                signals.append(result)

        events = {s.source: s.events for s in signals}
        timing_points, timing = score_timing(
            events.get("annotations", []), events.get("images", [])
        )
        confidence = compute_confidence(signals, timing_points)
        level = classify_confidence(confidence, [name for name in failed if name in WEIGHTS])
        timeline = build_timeline(events)

        opinion = None
        level_from_score = level
        if self.reasoner and level == "MEDIUM":
            opinion = await asyncio.to_thread(
                self.reasoner.reason, product_id, signals, confidence, timeline
            )
            if opinion and opinion.get("verdict") == "EVASIVE":
                level = "HIGH"
            # With a source missing, the AI has not seen enough to clear a product either.
            elif opinion and opinion.get("verdict") == "LEGITIMATE" and not failed:
                level = "LOW"

        return {
            "product_id": product_id,
            "confidence": confidence,
            "level": level,
            "level_from_score": level_from_score,
            "signals": [
                {"source": s.source, "score": s.raw_score, "count": s.count, "summary": s.summary}
                for s in signals
            ],
            "timing": timing,
            "timing_points": timing_points,
            "timeline": timeline,
            "llm_reasoning": opinion,
            "analysis_window_days": self.analysis_days,
            "sources_queried": len(self.sources),
            "sources_responded": len(signals),
            "sources_failed": failed,
        }

    async def analyze_batch(self, product_ids: list[str]) -> list[dict]:
        room = asyncio.Semaphore(AT_ONCE)

        async def one(product_id: str) -> dict:
            async with room:
                return await self.analyze(product_id)

        results = await asyncio.gather(*(one(p) for p in product_ids))
        return sorted(results, key=lambda r: (LEVELS.index(r["level"]), -r["confidence"]))


def build_timeline(events: dict[str, list[dict]]) -> list[dict]:
    """Decisions and suspicious picture changes in the order they happened, from both records."""
    lines = []
    for t in events.get("annotations", []):
        if t.get("when"):
            what = f"{t['from_status']} → {t['to_status']}"
            if t.get("pattern"):
                what += f" ({t['pattern'].replace('_', ' ')})"
            lines.append((t["when"], what))
    for c in events.get("images", []):
        if c.get("when"):
            where = f", picture {c['slot'] + 1}" if isinstance(c.get("slot"), int) else ""
            lines.append((c["when"], f"{c['pattern'].replace('_', ' ')}{where}"))
    lines.sort(key=lambda line: line[0])
    return [{"date": when.date().isoformat(), "what": what} for when, what in lines]
