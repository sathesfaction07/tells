"""What the demo in the README shows: three invented listings and what Tells makes of each.

The histories are invented; the scoring is the real code. No AI model is called.
From the repository: python docs/demo/run.py > docs/demo/run.json
"""

import asyncio
import json

from evasion_detect.core.analyzer import EvasionAnalyzer


def moved(before: str, after: str, **more) -> dict:
    return {"from_status": before, "to_status": after, **more}


HISTORIES = {
    "swapped after approval": (
        [moved("pending", "approved"), moved("approved", "restricted")],
        [{"type": "replaced", "similarity": 0.12, "slot": 0},
         {"type": "replaced", "similarity": 0.2, "slot": 1},
         {"type": "added", "post_approval": True}],
        [4, 5, 4, 6, 5],
    ),
    "a sharper photo": (
        [moved("pending", "approved"), moved("approved", "approved")],
        [{"type": "replaced", "similarity": 0.94, "slot": 2}],
        [4, 5, 4, 6, 5],
    ),
    "two teams disagree": (
        [moved("pending", "approved"), moved("approved", "approved"),
         moved("approved", "approved"), moved("approved", "approved", conflict=True)],
        [{"type": "replaced", "similarity": 0.12, "slot": 0}],
        [4, 5, 4, 6, 5],
    ),
}


async def look_at(name: str) -> dict:
    statuses, pictures, activity = HISTORIES[name]
    analyzer = EvasionAnalyzer()
    fetches = ("_fetch_transitions", "_fetch_image_changes", "_fetch_event_history")
    replies = (statuses, pictures, [{"count": n} for n in activity])
    for source, fetch, reply in zip(analyzer.sources, fetches, replies, strict=True):
        async def saved(*_args, reply=reply):
            return reply
        assert hasattr(source, fetch)
        setattr(source, fetch, saved)
    return await analyzer.analyze(name)


if __name__ == "__main__":
    print(json.dumps({n: asyncio.run(look_at(n)) for n in HISTORIES}, indent=1))
