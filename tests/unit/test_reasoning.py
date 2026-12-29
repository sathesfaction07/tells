import io
import json

import pytest

from evasion_detect.core.reasoning import LLMReasoner
from evasion_detect.core.scoring import Signal


class TestLLMReasoner:
    def test_parse_valid_json(self):
        reasoner = LLMReasoner.__new__(LLMReasoner)
        result = reasoner._parse('{"verdict": "EVASIVE", "reasoning": "clear pattern"}')
        assert result["verdict"] == "EVASIVE"

    def test_parse_json_in_prose(self):
        reasoner = LLMReasoner.__new__(LLMReasoner)
        result = reasoner._parse(
            'Here is my analysis:\n{"verdict": "LEGITIMATE", "reasoning": "normal"}\nEnd.'
        )
        assert result["verdict"] == "LEGITIMATE"

    def test_parse_malformed_returns_empty(self):
        reasoner = LLMReasoner.__new__(LLMReasoner)
        result = reasoner._parse("completely broken response")
        assert result == {}

    def test_build_prompt_includes_signals(self):
        reasoner = LLMReasoner.__new__(LLMReasoner)
        signals = [
            Signal(source="annotations", raw_score=75, count=3, summary="2x reversal"),
            Signal(source="images", raw_score=50, count=1, summary="1x swap"),
        ]
        prompt = reasoner._build_prompt("SKU-123", signals, 65.0)
        assert "SKU-123" in prompt
        assert "65.0" in prompt
        assert "ANNOTATIONS" in prompt
        assert "2x reversal" in prompt
        assert "IMAGES" in prompt


class StandInAI:
    def __init__(self, text=None, error=None):
        self.text, self.error, self.request = text, error, None

    def invoke_model(self, modelId, body, contentType):  # noqa: N803
        self.request = json.loads(body)
        if self.error:
            raise self.error
        blocks = [{"type": "thinking", "thinking": ""}, {"type": "text", "text": self.text}]
        return {"body": io.BytesIO(json.dumps({"content": blocks}).encode())}


def ask(**kwargs):
    ai = StandInAI(**kwargs)
    signals = [Signal(source="images", raw_score=50, count=1, summary="1x swap")]
    timeline = [{"date": "2026-01-02", "what": "full swap"}]
    return ai, LLMReasoner(client=ai).reason("SKU-1", signals, 50.0, timeline)


def test_an_answer_and_what_was_asked():
    ai, answer = ask(text='{"verdict": "EVASIVE", "reasoning": "r"}')
    assert answer["verdict"] == "EVASIVE"
    assert "2026-01-02: full swap" in ai.request["messages"][0]["content"]
    assert "temperature" not in ai.request  # current models refuse it


@pytest.mark.parametrize("text", ["", "[1]", "sorry", '{"verdict": "GUILTY"}', '{"verdict": null}'])
def test_an_answer_that_makes_no_sense_is_not_a_verdict(text):
    _, answer = ask(text=text)
    assert answer["verdict"] == "INCONCLUSIVE"
    assert answer["error"]


def test_a_failed_call_is_said_not_hidden():
    _, answer = ask(error=RuntimeError("no access"))
    assert answer["verdict"] == "INCONCLUSIVE"
    assert "no access" in answer["error"]
