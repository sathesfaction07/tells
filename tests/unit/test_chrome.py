"""The Chrome route against a small stand-in for Chrome that speaks the same protocol over a real
connection. It was also tried by hand with real Chrome and a test site that needs a sign-in."""

import asyncio
import json

import httpx
import pytest
import websockets

from evasion_detect.sources import cdp
from evasion_detect.sources.cdp import CDPClient, ChromeFetcher
from evasion_detect.sources.histories import HistoryError

PAGE = {"type": "page", "url": "https://tool.example/home"}


def with_chrome(monkeypatch, reply, use, tabs=None):
    """Run `use(fetcher)` against a stand-in Chrome that answers each command with `reply`."""

    async def main():
        async def tab(connection):
            async for message in connection:
                command = json.loads(message)
                answer = reply(command)
                if answer is None:
                    return
                await connection.send(json.dumps({"method": "Some.event"}))
                await connection.send(json.dumps({"id": command["id"], **answer}))

        async with websockets.serve(tab, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            listing = [
                {"type": "service_worker", "url": "https://tool.example/sw.js"},
                *({**t, "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}"} for t in tabs or [PAGE]),
            ]
            real = httpx.AsyncClient
            transport = httpx.MockTransport(lambda r: httpx.Response(200, json=listing))
            monkeypatch.setattr(
                cdp.httpx, "AsyncClient", lambda **k: real(transport=transport, **k)
            )
            fetcher = ChromeFetcher()
            try:
                return await use(fetcher)
            finally:
                await fetcher.close()

    return asyncio.run(asyncio.wait_for(main(), 10))


def page_says(status, body):
    value = {"status": status, "body": body}
    return lambda command: {"result": {"result": {"type": "object", "value": value}}}


def test_the_page_fetches_with_its_own_sign_in(monkeypatch):
    asked = []

    def reply(command):
        asked.append(command)
        return page_says(200, '{"changes": []}')(command)

    async def use(get):
        return await asyncio.gather(*(get(f"https://tool.example/x?n={n}") for n in range(3)))

    assert with_chrome(monkeypatch, reply, use) == [{"changes": []}] * 3
    assert {c["method"] for c in asked} == {"Runtime.evaluate"}  # it opens and clicks nothing
    assert 'credentials: "include"' in asked[0]["params"]["expression"]
    assert len({c["id"] for c in asked}) == 3


@pytest.mark.parametrize(
    "reply, message",
    [
        (page_says(401, ""), "answered 401"),
        (page_says(200, "<html>"), "signed in"),
        (lambda c: {"error": {"message": "no such method"}}, "no such method"),
        (
            lambda c: {
                "result": {"exceptionDetails": {"exception": {"description": "TypeError: x\n y"}}}
            },
            "TypeError: x",
        ),
        (lambda c: None, "closed"),
    ],
)
def test_what_can_go_wrong(monkeypatch, reply, message):
    with pytest.raises(HistoryError, match=message):
        with_chrome(monkeypatch, reply, lambda get: get("https://tool.example/x"))


def test_only_a_tab_of_the_same_site_is_used(monkeypatch):
    other = [{"type": "page", "url": "https://tool.example.evil.test/"}]
    with pytest.raises(HistoryError, match="No Chrome tab has https://tool.example open"):
        with_chrome(
            monkeypatch, page_says(200, "{}"), lambda get: get("https://tool.example/x"), other
        )


def test_chrome_not_running_is_explained():
    with pytest.raises(HistoryError, match="--remote-debugging-port=1 "):
        asyncio.run(CDPClient(port=1).connect("https://tool.example"))
