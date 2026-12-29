"""Ask a system for data through a Chrome tab where you are already signed in.

Chrome started with --remote-debugging-port lets a program on the same computer talk to its tabs.
Tells asks the tab that has the system open to fetch the address itself, so the request carries
your sign-in and Tells never sees a password or a cookie. It opens and clicks nothing.
"""

import asyncio
import itertools
import json
import logging
from typing import Any
from urllib.parse import urlsplit

import httpx
import websockets

from .histories import HistoryError

logger = logging.getLogger("evasion_detect")

FETCH = """fetch(%s, {credentials: "include", headers: {Accept: "application/json"}})
  .then(async r => ({status: r.status, body: await r.text()}))"""


class CDPClient:
    """One connection to one tab."""

    def __init__(self, port: int = 9222) -> None:
        self.port = port
        self._ws: Any = None
        self._ids = itertools.count(1)
        self._waiting: dict[int, asyncio.Future] = {}
        self._listener: asyncio.Task | None = None

    async def connect(self, origin: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                tabs = (await client.get(f"http://127.0.0.1:{self.port}/json")).json()
        except (httpx.HTTPError, ValueError) as e:
            raise HistoryError(
                f"Chrome is not answering on port {self.port}. Was it started with "
                f"--remote-debugging-port={self.port} and its own --user-data-dir?"
            ) from e
        # Only a tab of the same site can use that site's sign-in.
        tab = next(
            (t for t in tabs if t.get("type") == "page" and origin_of(t.get("url", "")) == origin),
            None,
        )
        if tab is None:
            raise HistoryError(f"No Chrome tab has {origin} open. Open it there and sign in")
        self._ws = await websockets.connect(tab["webSocketDebuggerUrl"], max_size=10 * 1024 * 1024)
        self._listener = asyncio.create_task(self._listen())

    async def disconnect(self) -> None:
        if self._ws:
            await self._ws.close()
        if self._listener:
            await self._listener

    async def send(self, method: str, params: dict | None = None, timeout: float = 30.0) -> dict:
        number = next(self._ids)
        answer = asyncio.get_running_loop().create_future()
        self._waiting[number] = answer
        try:
            message = {"id": number, "method": method, "params": params or {}}
            await self._ws.send(json.dumps(message))
            return await asyncio.wait_for(answer, timeout)
        except asyncio.TimeoutError as e:
            raise HistoryError(f"Chrome did not answer within {timeout:.0f} seconds") from e
        except websockets.ConnectionClosed as e:
            raise HistoryError("The Chrome tab was closed") from e
        finally:
            self._waiting.pop(number, None)

    async def evaluate(self, expression: str, timeout: float = 30.0) -> Any:
        answer = await self.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            timeout=timeout,
        )
        if "exceptionDetails" in answer:
            error = answer["exceptionDetails"].get("exception", {}).get("description", "unknown")
            raise HistoryError(f"The page could not do it: {error.splitlines()[0]}")
        return answer.get("result", {}).get("value")

    async def _listen(self) -> None:
        try:
            async for message in self._ws:
                data = json.loads(message)
                answer = self._waiting.get(data.get("id"))
                if answer is None or answer.done():
                    continue
                if "error" in data:
                    text = data["error"].get("message", "unknown")
                    answer.set_exception(HistoryError(f"Chrome refused: {text}"))
                else:
                    answer.set_result(data.get("result", {}))
        except websockets.ConnectionClosed:
            pass
        finally:
            for answer in self._waiting.values():
                if not answer.done():
                    answer.set_exception(HistoryError("The Chrome tab was closed"))


class ChromeFetcher:
    """A `get` for WebHistories that goes through your Chrome tabs."""

    def __init__(self, port: int = 9222) -> None:
        self.port = port
        self._clients: dict[str, CDPClient] = {}
        self._lock = asyncio.Lock()

    async def __call__(self, url: str) -> Any:
        origin = origin_of(url)
        async with self._lock:
            if origin not in self._clients:
                client = CDPClient(self.port)
                await client.connect(origin)
                self._clients[origin] = client
        answer = await self._clients[origin].evaluate(FETCH % json.dumps(url))
        if not isinstance(answer, dict) or answer.get("status") != 200:
            status = answer.get("status") if isinstance(answer, dict) else "nothing"
            raise HistoryError(f"the system answered {status}")
        try:
            return json.loads(answer["body"])
        except ValueError as e:
            raise HistoryError("the system did not answer with data. Are you signed in?") from e

    async def close(self) -> None:
        for client in self._clients.values():
            await client.disconnect()


def origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()
