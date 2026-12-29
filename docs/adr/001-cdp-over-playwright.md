# ADR-001: Chrome's own connection instead of Playwright

## Status
Accepted

## Context
The records may sit in systems that need a sign-in. Tells should use the sign-in a person already has, without asking for a password and without taking over the browser.

## Decision
Connect to a Chrome started with `--remote-debugging-port`, using the Chrome DevTools Protocol over a WebSocket, and ask an open tab to fetch the data.

## Why
- The request comes from the page, so it carries the person's sign-in. Tells never handles passwords or cookies.
- One command is enough (`Runtime.evaluate`). Playwright can also attach to a running Chrome, but it is a large package with much more than is needed here.

## Costs
- The connection code is ours to look after: about 150 lines, tested against a stand-in and tried by hand with real Chrome.
- Current Chrome versions ignore the debugging port on your everyday profile. It takes a separate `--user-data-dir`, where you have to sign in once.
- While that Chrome runs, any program on the computer can control it.

## Earlier version
The first version of this record said Tells watched network traffic passively. The code never did: the connection was written but not used.
