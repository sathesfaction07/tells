"""Whether the pictures changed after the listing was approved. Neither record shows this alone:
the approval is in one system and the pictures are in another."""

from datetime import timedelta

SOON = timedelta(days=30)
CHANGED_AFTER_APPROVAL = 15
THEN_RESTRICTED = 10


def score_timing(transitions: list[dict], suspicious_images: list[dict]) -> tuple[float, str]:
    """Points and a plain sentence. Events without a date can't be placed, so they don't count."""
    approvals = [t["when"] for t in transitions if t.get("to_status") == "approved" and t["when"]]
    restrictions = [
        t["when"] for t in transitions if t.get("to_status") == "restricted" and t["when"]
    ]
    after = []
    for change in suspicious_images:
        when = change["when"]
        before = [a for a in approvals if when and a <= when]
        # The change must follow an approval that still stood: not one already taken back.
        if before and when - max(before) <= SOON:
            if not any(max(before) < r <= when for r in restrictions):
                after.append(change)
    if not after:
        return 0.0, ""

    first = min(c["when"] for c in after)
    days = (first - max(a for a in approvals if a <= first)).days
    text = f"pictures changed {days} day{'' if days == 1 else 's'} after approval"
    if any(first < r <= first + SOON * 3 for r in restrictions):
        return CHANGED_AFTER_APPROVAL + THEN_RESTRICTED, text + ", then the approval was taken back"
    return CHANGED_AFTER_APPROVAL, text
