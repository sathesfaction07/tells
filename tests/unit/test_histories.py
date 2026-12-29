"""Reading histories from a file and from the web, and what an outage does to a verdict."""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from evasion_detect.core.analyzer import EvasionAnalyzer
from evasion_detect.sources import histories as module
from evasion_detect.sources.histories import FileHistories, HistoryError, WebHistories

LABELLED = Path(__file__).parents[1] / "data" / "labelled_histories.json"
LONG_AGO = datetime(2000, 1, 1, tzinfo=timezone.utc)


def in_memory(products):
    source = FileHistories.__new__(FileHistories)
    source.products = products
    return source


def analyze(product, days=364):
    return asyncio.run(EvasionAnalyzer(in_memory({"P": product}), days).analyze("P"))


def moved(days_ago, before, after, **more):
    return {"days_ago": days_ago, "from_status": before, "to_status": after, **more}


def swapped(days_ago, slot=1, similarity=0.05):
    return {"days_ago": days_ago, "type": "replaced", "similarity": similarity, "slot": slot}


def wrong_in(part):
    products = json.loads(LABELLED.read_text(encoding="utf-8"))[part]
    results = asyncio.run(EvasionAnalyzer(in_memory(products)).analyze_batch(list(products)))
    return [
        r["product_id"]
        for r in results
        if ("leave" if r["level"] == "LOW" else "look") != products[r["product_id"]]["want"]
    ]


def test_the_labelled_histories():
    assert wrong_in("practice") == []
    # Written after the points were settled and scored once. The README quotes this result.
    assert wrong_in("held_back") == ["rebrand: all six photos new, long after approval"]


def test_harmless_events_do_not_hide_the_ones_that_matter():
    evidence = [moved(60, "pending", "approved"), moved(30, "approved", "restricted")]
    padding = [moved(200 - i, "approved", "approved") for i in range(50)]
    changes = [swapped(55, 0), swapped(55, 1)]
    plain = analyze({"transitions": evidence, "changes": changes, "history": []})
    padded = analyze({"transitions": padding + evidence, "changes": changes, "history": []})
    assert padded["confidence"] == plain["confidence"]
    assert plain["level"] == "HIGH"


class TestTiming:
    def timing(self, transitions, changes):
        return analyze({"transitions": transitions, "changes": changes, "history": []})[
            "timing_points"
        ]

    def test_soon_after_approval_counts_and_before_it_does_not(self):
        approved = moved(50, "pending", "approved")
        assert self.timing([approved], [swapped(45)]) == 15
        assert self.timing([approved], [swapped(60)]) == 0
        assert self.timing([approved], [swapped(10)]) == 0  # 40 days later

    def test_a_restriction_that_follows_adds_more(self):
        transitions = [moved(50, "pending", "approved"), moved(30, "approved", "restricted")]
        assert self.timing(transitions, [swapped(45)]) == 25

    def test_an_approval_already_taken_back_does_not_count(self):
        transitions = [moved(50, "pending", "approved"), moved(48, "approved", "restricted")]
        assert self.timing(transitions, [swapped(45)]) == 0

    def test_events_without_dates_still_score_but_get_no_timing(self):
        change = {"type": "replaced", "similarity": 0.1, "slot": 0}
        result = analyze({"transitions": [], "changes": [change], "history": []})
        assert (result["confidence"], result["timing_points"]) == (12, 0)


def test_the_timeline_puts_both_records_in_order():
    transitions = [moved(30, "approved", "restricted"), moved(60, "pending", "approved")]
    result = analyze({"transitions": transitions, "changes": [swapped(55, 0)], "history": []})
    assert [e["what"] for e in result["timeline"]] == [
        "pending → approved",
        "full swap, picture 1",
        "approved → restricted (approval reversal)",
    ]


def test_events_before_the_window_are_left_out():
    old = {"transitions": [moved(100, "approved", "restricted")], "changes": [], "history": []}
    assert analyze(old)["confidence"] == 30
    assert analyze(old, days=90)["confidence"] == 0


class TestAnOutageIsNotACleanBill:
    def web(self, monkeypatch, handler):
        real = httpx.AsyncClient
        monkeypatch.setattr(
            module.httpx,
            "AsyncClient",
            lambda **k: real(transport=httpx.MockTransport(handler), **k),
        )
        return WebHistories({"annotations": "http://a", "images": "http://b/"})

    def test_nothing_answers(self, monkeypatch):
        def refuse(request):
            raise httpx.ConnectError("refused", request=request)

        result = asyncio.run(EvasionAnalyzer(self.web(monkeypatch, refuse)).analyze("P"))
        assert result["level"] == "INCOMPLETE"  # used to be LOW, "no action needed"
        assert result["sources_responded"] == 0
        assert set(result["sources_failed"]) == {"annotations", "images"}

    @pytest.mark.parametrize(
        "reply",
        [
            httpx.Response(500),
            httpx.Response(200, text="<html>Please sign in</html>"),
            httpx.Response(200, json={"error": "x"}),
            httpx.Response(200, json={"changes": "none"}),
            httpx.Response(200, json={"changes": [{"date": "yesterday"}]}),
            httpx.Response(200, json={"changes": [{"type": "replaced", "similarity": "x"}]}),
        ],
    )
    def test_one_bad_answer(self, monkeypatch, reply):
        def handler(request):
            return reply if request.url.host == "b" else httpx.Response(200, json=clean)

        clean = {"transitions": []}
        result = asyncio.run(EvasionAnalyzer(self.web(monkeypatch, handler)).analyze("P"))
        assert result["level"] == "INCOMPLETE"
        assert list(result["sources_failed"]) == ["images"]

    def test_the_address_asked(self, monkeypatch):
        seen = []

        def handler(request):
            seen.append((request.url.raw_path.split(b"?")[0], request.url.params["since"][:4]))
            return httpx.Response(200, json={"transitions": [], "changes": []})

        asyncio.run(EvasionAnalyzer(self.web(monkeypatch, handler)).analyze("a/../b"))
        year = str((datetime.now(timezone.utc) - timedelta(days=364)).year)
        assert sorted(seen) == [
            (b"/annotations/a%2F..%2Fb/history", year),
            (b"/images/a%2F..%2Fb/changes", year),
        ]

    def test_an_opinion_cannot_clear_a_product_half_seen(self):
        class Lenient:
            def reason(self, *args):
                return {"verdict": "LEGITIMATE"}

        product = {
            "transitions": [moved(50 - i, "approved", "restricted") for i in range(2)],
            "changes": "broken",
        }
        analyzer = EvasionAnalyzer(in_memory({"P": product}), reasoner=Lenient())
        assert asyncio.run(analyzer.analyze("P"))["level"] == "MEDIUM"


class TestFiles:
    def test_a_file_that_is_no_use_says_so(self, tmp_path):
        path = tmp_path / "h.json"
        for text in ("{", "[]"):
            path.write_text(text, encoding="utf-8")
            with pytest.raises(HistoryError):
                FileHistories(path)

    def test_a_product_or_part_that_is_missing(self):
        source = in_memory({"P": {"transitions": []}})
        for kind, product in (("annotations", "Q"), ("images", "P")):
            with pytest.raises(HistoryError):
                asyncio.run(source.fetch(kind, product, LONG_AGO))
