import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path


def generate_brief(result: dict, output_path: Path | None = None) -> str:
    product_id = result["product_id"]
    opinion = result.get("llm_reasoning")
    failed = result.get("sources_failed") or {}

    lines = [
        f"# Investigation Brief: {product_id}",
        f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        "",
        f"## Verdict: {result['level']} ({result['confidence']:.1f}/100)",
        "",
    ]
    if failed:
        lines.append("**Not everything could be checked, so the score may be too low:**")
        lines += [f"- {name}: {why}" for name, why in failed.items()] + [""]

    if opinion:
        lines.append(f"**LLM Assessment:** {opinion.get('verdict', 'N/A')}")
        lines.append(f"> {opinion.get('error') or opinion.get('reasoning', '')}")
        for title, key in (
            ("Alternative explanation", "alternative_explanation"),
            ("Recommended action", "recommended_action"),
        ):
            if opinion.get(key):
                lines += ["", f"**{title}:** {opinion[key]}"]
        before = result.get("level_from_score", result["level"])
        if before != result["level"]:
            lines += ["", f"The score alone said {before}. The AI moved it to {result['level']}."]
        lines.append("")

    lines += ["## Signal Breakdown", ""]
    for signal in result.get("signals", []):
        name = signal["source"].title()
        lines.append(f"### {name} (score: {signal['score']:.0f}/100, events: {signal['count']})")
        lines += [signal["summary"], ""]
    if result.get("timing"):
        lines += [f"### Timing (+{result['timing_points']:.0f} points)", result["timing"], ""]

    if result.get("timeline"):
        lines += ["## Timeline", ""]
        lines += [f"- {e['date']}: {e['what']}" for e in result["timeline"]] + [""]

    lines.append("## Metadata")
    lines.append(f"- Analysis window: {result.get('analysis_window_days', 364)} days")
    lines.append(f"- Sources queried: {result.get('sources_queried', 0)}")
    lines.append(f"- Sources responded: {result.get('sources_responded', 0)}")

    brief = "\n".join(lines) + "\n"
    if output_path:
        output_path.mkdir(parents=True, exist_ok=True)
        (output_path / brief_name(product_id)).write_text(brief, encoding="utf-8")
    return brief


def brief_name(product_id: str) -> str:
    """A safe file name. IDs with other characters get a short code so that two can't collide."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", product_id)[:80]
    if safe != product_id:
        safe += "-" + hashlib.sha256(product_id.encode()).hexdigest()[:8]
    return f"brief_{safe}.md"
