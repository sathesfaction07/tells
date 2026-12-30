"""What changed after someone approved it? For records: suppliers, customers, price lists.

The input is the history most systems can export: who approved, changed or used a record, and when.
"Used" is whatever makes a wrong record expensive: an invoice paid, goods shipped.

No points here. Every finding is a fact from the history, and there are three results:

    STOP    a changed value was used, and nobody had approved it
    CHECK   something has to be looked at before the record is used again
    OK      what is used is what was approved
"""

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

STOP, CHECK, OK = "STOP", "CHECK", "OK"
NEEDED = ("date", "record", "event")


@dataclass
class Event:
    date: datetime
    record: str
    event: str  # approved, changed, withdrawn, or any other word for a use, such as paid
    field: str = ""
    old: str = ""
    new: str = ""
    who: str = ""


@dataclass
class Finding:
    level: str
    text: str


@dataclass
class Record:
    name: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def level(self) -> str:
        levels = {f.level for f in self.findings}
        return STOP if STOP in levels else CHECK if CHECK in levels else OK


def same(a: str, b: str) -> bool:
    """`DE12 3456` and `de123456` are one account."""
    return plain(a) == plain(b)


def plain(value: str) -> str:
    return re.sub(r"[\s.\-/]", "", value).casefold()


def read_events(path: Path) -> list[Event]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")  # what Excel writes on Windows
    first = text.split("\n", 1)[0]
    rows = csv.DictReader(
        text.splitlines(), delimiter=";" if first.count(";") > first.count(",") else ","
    )
    names = {(n or "").strip().lower(): n for n in rows.fieldnames or []}
    missing = [n for n in NEEDED if n not in names]
    if missing:
        raise ValueError(f"{path.name} needs the column(s) {', '.join(missing)}")
    events = []
    for number, row in enumerate(rows, start=2):
        get = {k: " ".join((row.get(names[k]) or "").split()) for k in names}
        if not any(get.values()):
            continue
        where = f"{path.name}, row {number}"
        try:
            date = datetime.fromisoformat(get["date"]).replace(tzinfo=None)
        except ValueError:
            raise ValueError(
                f"{where}: {get['date']!r} is not a date like 2026-03-31 or 2026-03-31 14:05"
            ) from None
        if not get["record"] or not get["event"]:
            raise ValueError(f"{where}: no {'record' if not get['record'] else 'event'}")
        event = get["event"].lower()
        if event == "changed" and not get.get("field"):
            raise ValueError(f"{where}: changed, but the column field doesn't say what")
        events.append(Event(date, get["record"], event, get.get("field", "").lower(),
                            get.get("old", ""), get.get("new", ""), get.get("who", "")))
    if not events:
        raise ValueError(f"{path.name}: no events")
    return sorted(events, key=lambda e: e.date)  # keeps the order in the file for equal dates


def _day(date: datetime) -> str:
    return f"{date:%d %b %Y}".lstrip("0")


@dataclass
class _Change:
    """A field that isn't what was approved."""

    approved: str
    now: str
    date: datetime
    who: str
    used: bool = False


def check_record(name: str, events: list[Event], owners: dict[str, set[str]]) -> Record:
    """`owners` says which records have had a value, for accounts that turn up twice."""
    result = Record(name)
    say = result.findings.append
    approved: Event | None = None
    withdrawn = False
    values: dict[str, str] = {}
    open_changes: dict[str, _Change] = {}

    for e in events:
        if e.event == "approved":
            own = [f for f, c in open_changes.items() if c.who and same(c.who, e.who)]
            if own:
                say(Finding(CHECK, f"{' and '.join(own)} changed and approved by the same person, "
                                   f"{e.who}, on {_day(e.date)}"))
            approved, withdrawn, open_changes = e, False, {}
        elif e.event == "withdrawn":
            withdrawn = True
        elif e.event == "changed":
            before = values.get(e.field)
            if before is not None and e.old and not same(before, e.old):
                say(Finding(CHECK, f"the history has a gap: {e.field} was {before}, and the change "
                                   f"on {_day(e.date)} starts from {e.old}"))
            start = e.old or before or ""
            values[e.field] = e.new
            if approved is None or same(start, e.new):
                continue
            change = open_changes.get(e.field)
            if change is None:
                open_changes[e.field] = _Change(start, e.new, e.date, e.who)
            elif same(change.approved, e.new):
                if change.used:
                    say(Finding(STOP, f"{e.field} was changed back on {_day(e.date)}, after it "
                                      "had been used"))
                del open_changes[e.field]
            else:
                change.now, change.date, change.who = e.new, e.date, e.who
            others = sorted(owners.get(plain(e.new), set()) - {name})
            if others and not same(e.new, ""):
                say(Finding(CHECK, f"the new {e.field} {e.new} also belongs to "
                                   f"{', '.join(others)}"))
        else:  # a use
            when = f"{e.event} on {_day(e.date)}"
            if approved is None:
                say(Finding(CHECK, f"{when}, and never approved before that"))
                continue
            if withdrawn:
                say(Finding(STOP, f"{when}, after the approval was withdrawn"))
            for changed, change in open_changes.items():
                change.used = True
                say(Finding(STOP, f"{when}, though the {changed} had changed and nobody approved "
                                  "it: "
                                  f"{change.approved or 'empty'} became {change.now or 'empty'} on "
                                  f"{_day(change.date)}" + (f", by {change.who}" * bool(change.who))
                                  ))
            known = values.get(e.field)
            if e.new and known is not None and e.field not in open_changes \
                    and not same(e.new, known):
                say(Finding(STOP, f"{when} to {e.field} {e.new}, and the record says {known}"))

    for changed, change in open_changes.items():
        if not change.used:
            say(Finding(CHECK, f"{changed} changed on {_day(change.date)}, after the approval on "
                               f"{_day(approved.date) if approved else '?'}, and not approved "
                               f"again: {change.approved or 'empty'} became "
                               f"{change.now or 'empty'}"))
    return result


def check_records(events: list[Event]) -> list[Record]:
    owners: dict[str, set[str]] = {}
    for e in events:
        for value in (e.old, e.new):
            if len(re.findall(r"\d", value)) >= 6 and e.event == "changed":
                owners.setdefault(plain(value), set()).add(e.record)
    names = list(dict.fromkeys(e.record for e in events))
    found = [check_record(n, [e for e in events if e.record == n], owners) for n in names]
    return sorted(found, key=lambda r: [STOP, CHECK, OK].index(r.level))
