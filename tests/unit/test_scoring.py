import pytest

from evasion_detect.core.scoring import Signal, classify_confidence, compute_confidence


def signal(source, score):
    return Signal(source=source, raw_score=score, count=1, summary="")


@pytest.mark.parametrize(
    "scores, expected",
    [
        ({}, 0),
        ({"annotations": 80, "images": 90}, 84),
        ({"annotations": 100}, 60),
        ({"images": 100}, 40),  # used to be 33 when the other sources found nothing: LOW
        ({"annotations": 0, "images": 100, "anomaly": 0}, 40),
        ({"annotations": 100, "images": 100, "anomaly": 100}, 100),
        ({"annotations": 0, "images": 0}, 0),
        ({"anomaly": 100}, 0),  # a busy month proves nothing alone
        ({"images": 100, "anomaly": 100}, 50),
    ],
)
def test_confidence(scores, expected):
    assert compute_confidence([signal(k, v) for k, v in scores.items()]) == expected


def test_finding_nothing_in_one_source_never_lowers_the_others():
    alone = compute_confidence([signal("images", 85)])
    assert compute_confidence([signal("images", 85), signal("annotations", 0)]) == alone


def test_timing_needs_evidence_to_add_to():
    assert compute_confidence([signal("images", 0)], timing_points=25) == 0
    assert compute_confidence([signal("images", 50)], timing_points=25) == 45


@pytest.mark.parametrize(
    "score, level", [(95, "HIGH"), (70, "HIGH"), (69.9, "MEDIUM"), (40, "MEDIUM"), (39.9, "LOW")]
)
def test_levels(score, level):
    assert classify_confidence(score) == level


def test_a_low_score_with_a_source_missing_is_not_low():
    assert classify_confidence(0, ["images"]) == "INCOMPLETE"
    assert classify_confidence(75, ["images"]) == "HIGH"  # what is missing can only add
