import json
import logging
import re
from typing import Any

from .scoring import Signal

logger = logging.getLogger("evasion_detect")

VERDICTS = ("EVASIVE", "LEGITIMATE", "INCONCLUSIVE")
MODEL = "us.anthropic.claude-haiku-5-5"

SYSTEM_PROMPT = """You analyze evidence of potentially evasive merchant behavior on an e-commerce platform. You receive signals from multiple data sources and determine whether the pattern indicates intentional manipulation or has a legitimate explanation.

Rules:
1. Be specific. Cite the exact signals that support your conclusion.
2. Consider legitimate explanations: seasonal relisting, brand refresh, honest mistakes.
3. If evidence is mixed, or a source is missing, answer INCONCLUSIVE. Don't force a conclusion.
4. Output valid JSON only."""

RESPONSE_SCHEMA = """
Respond with:
{
    "verdict": "EVASIVE" | "LEGITIMATE" | "INCONCLUSIVE",
    "reasoning": "<2-3 sentences explaining your conclusion>",
    "key_evidence": ["<most compelling signal 1>", "<signal 2>"],
    "alternative_explanation": "<most plausible innocent explanation, or null>",
    "recommended_action": "<what a human investigator should do next>"
}"""


class LLMReasoner:
    def __init__(self, region: str = "us-east-1", model: str = MODEL, client: Any = None) -> None:
        if client is None:
            import boto3  # only needed with --llm

            client = boto3.client("bedrock-runtime", region_name=region)
        self.client = client
        self.model = model

    def reason(
        self,
        product_id: str,
        signals: list[Signal],
        confidence: float,
        timeline: list[dict] | None = None,
    ) -> dict:
        """The AI's view. Always a dict; "error" is there when it could not give one."""
        prompt = self._build_prompt(product_id, signals, confidence, timeline or [])
        try:
            response = self.client.invoke_model(
                modelId=self.model,
                body=json.dumps(
                    {
                        "anthropic_version": "bedrock-2023-05-31",
                        "max_tokens": 1000,
                        "thinking": {"type": "disabled"},
                        "system": SYSTEM_PROMPT,
                        "messages": [{"role": "user", "content": prompt + RESPONSE_SCHEMA}],
                    }
                ),
                contentType="application/json",
            )
            body = json.loads(response["body"].read())
            text = "".join(b["text"] for b in body["content"] if b.get("type", "text") == "text")
        except Exception as e:
            logger.warning(f"LLM reasoning failed: {e}")
            return {"verdict": "INCONCLUSIVE", "error": f"The AI could not be asked: {e}"}

        answer = self._parse(text)
        if answer.get("verdict") not in VERDICTS:
            return {"verdict": "INCONCLUSIVE", "error": "The AI's answer could not be read"}
        return answer

    def _build_prompt(
        self,
        product_id: str,
        signals: list[Signal],
        confidence: float,
        timeline: list[dict] | None = None,
    ) -> str:
        parts = [
            f"Product: {product_id}",
            f"Overall confidence score: {confidence:.1f}/100",
            "",
            "EVIDENCE:",
        ]
        for signal in signals:
            parts.append(
                f"\n[{signal.source.upper()}] Score: {signal.raw_score:.0f}/100, Events: {signal.count}"
            )
            parts.append(f"  Summary: {signal.summary}")
        if timeline:
            parts.append("\nTIMELINE:")
            parts += [f"  {e['date']}: {e['what']}" for e in timeline]

        parts.append("\nIs this pattern evasive behavior or is there a legitimate explanation?")
        return "\n".join(parts)

    def _parse(self, text: str) -> dict:
        match = re.search(r"\{[\s\S]*\}", text)
        try:
            answer = json.loads(match.group()) if match else {}
        except json.JSONDecodeError:
            return {}
        return answer if isinstance(answer, dict) else {}
