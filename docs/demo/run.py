"""What the demo in the README shows: three invented listings and what Tells makes of each.

The histories are invented; the scoring is the real code. No AI model is called.
From the repository: python docs/demo/run.py > docs/demo/run.json
"""

import asyncio
import json

from evasion_detect.cli import SAMPLES
from evasion_detect.core.analyzer import EvasionAnalyzer
from evasion_detect.sources.histories import FileHistories

SHOWN = {
    "swapped after approval": "SAMPLE-SWAPPED",
    "a sharper photo": "SAMPLE-SHARPER-PHOTO",
    "two teams disagree": "SAMPLE-DISPUTED",
}


def look_at(product_id: str) -> dict:
    result = asyncio.run(EvasionAnalyzer(FileHistories(SAMPLES)).analyze(product_id))
    del result["timeline"]  # its dates count back from today, so they would change every day
    return result


if __name__ == "__main__":
    print(json.dumps({name: look_at(p) for name, p in SHOWN.items()}, indent=1))
