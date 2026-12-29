"""Where the histories come from: a file, web addresses, or web addresses through your Chrome.

Whatever goes wrong here raises HistoryError. An outage must never look like a clean history.
"""

import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import httpx

ANNOTATIONS, IMAGES, ACTIVITY = "annotations", "images", "activity"
PATHS = {
    ANNOTATIONS: ("/annotations/{}/history", "transitions"),
    IMAGES: ("/images/{}/changes", "changes"),
    ACTIVITY: ("/events/{}/history", "history"),
}
Get = Callable[[str], Awaitable[Any]]


class HistoryError(Exception):
    pass


def read_date(value: Any, days_ago: Any = None) -> datetime | None:
    if isinstance(days_ago, int):  # the samples use this, so that they never grow too old
        return datetime.now(timezone.utc) - timedelta(days=days_ago)
    if value in (None, ""):
        return None
    try:
        when = datetime.fromisoformat(str(value))
    except ValueError as e:
        raise HistoryError(f"{str(value)[:40]!r} is not a date like 2026-03-31") from e
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def clean_events(events: Any, cutoff: datetime) -> list[dict]:
    """Events since the cutoff, oldest first, each with its date read into "when"."""
    if not isinstance(events, list) or not all(isinstance(e, dict) for e in events):
        raise HistoryError("the answer is not a list of events")
    dated = [{**e, "when": read_date(e.get("date"), e.get("days_ago"))} for e in events]
    kept = [e for e in dated if e["when"] is None or e["when"] >= cutoff]
    # The order matters to the activity check, so events without a date keep their places.
    if all(e["when"] for e in kept):
        kept.sort(key=lambda e: e["when"])
    return kept


class FileHistories:
    """A JSON file: {"SKU-1": {"transitions": [...], "changes": [...], "history": [...]}}"""

    kinds = (ANNOTATIONS, IMAGES, ACTIVITY)

    def __init__(self, path: Path) -> None:
        try:
            self.products = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise HistoryError(f"{path} could not be read: {e}") from e
        if not isinstance(self.products, dict):
            raise HistoryError(f"{path} must hold one entry for each product ID")

    async def fetch(self, kind: str, product_id: str, cutoff: datetime) -> list[dict]:
        product = self.products.get(product_id)
        if not isinstance(product, dict):
            raise HistoryError(f"{product_id} is not in the file")
        name = PATHS[kind][1]
        if name not in product:
            raise HistoryError(f'"{name}" is missing for {product_id}')
        return clean_events(product[name], cutoff)


class WebHistories:
    """Asks each system's address. `get` fetches one address and returns the JSON it holds."""

    def __init__(self, addresses: dict[str, str], get: Get | None = None) -> None:
        self.addresses = {k: v.rstrip("/") for k, v in addresses.items() if v}
        self.kinds = tuple(k for k in PATHS if k in self.addresses)
        self.get = get or get_json

    async def fetch(self, kind: str, product_id: str, cutoff: datetime) -> list[dict]:
        path, name = PATHS[kind]
        url = self.addresses[kind] + path.format(quote(product_id, safe=""))
        data = await self.get(f"{url}?{urlencode({'since': cutoff.isoformat()})}")
        if not isinstance(data, dict) or name not in data:
            raise HistoryError(f'the answer has no "{name}"')
        return clean_events(data[name], cutoff)


async def get_json(url: str) -> Any:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as e:
        raise HistoryError(f"the system answered {e.response.status_code}") from e
    except (httpx.HTTPError, ValueError) as e:
        raise HistoryError(f"no usable answer ({type(e).__name__})") from e
