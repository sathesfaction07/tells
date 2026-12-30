"""`tells records`: was a changed value used that nobody approved?"""

import random
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner

from evasion_detect.cli import main
from evasion_detect.core.records import CHECK, OK, STOP, Event, check_records, read_events

SUPPLIERS = Path(__file__).parents[2] / "examples" / "suppliers.csv"
START = datetime(2026, 1, 1)


def log(*events):
    """("changed", field, old, new, who) or ("approved", who) or ("paid",), a day apart."""
    out = []
    for day, (name, *rest) in enumerate(events):
        field, old, new, who = rest if len(rest) == 4 else ("", "", "", *(rest or [""]))
        out.append(Event(START + timedelta(days=day), "S", name, field, old, new, who))
    return out


def level(*events):
    [record] = check_records(log(*events))
    return record.level


BEGIN = (("changed", "account", "", "111111", "Ada"), ("approved", "Bo"))
SWAP = ("changed", "account", "111111", "222222", "Ada")
BACK = ("changed", "account", "222222", "111111", "Ada")


@pytest.mark.parametrize(("events", "expected"), [
    ((*BEGIN, ("paid",)), OK),
    ((*BEGIN, SWAP, ("paid",)), STOP),
    ((*BEGIN, SWAP), CHECK),
    ((*BEGIN, SWAP, ("approved", "Bo"), ("paid",)), OK),
    ((*BEGIN, SWAP, ("approved", "Ada"), ("paid",)), CHECK),
    ((*BEGIN, SWAP, ("approved", "ada"), ("paid",)), CHECK),
    ((*BEGIN, SWAP, BACK, ("paid",)), OK),
    ((*BEGIN, SWAP, ("paid",), BACK), STOP),
    ((*BEGIN, SWAP, ("paid",), ("approved", "Bo")), STOP),
    ((*BEGIN, ("withdrawn", "Bo"), ("paid",)), STOP),
    ((*BEGIN, ("withdrawn", "Bo"), ("approved", "Bo"), ("paid",)), OK),
    ((BEGIN[0], ("paid",)), CHECK),
    ((*BEGIN, ("changed", "account", "111111", "11 11-11", "Ada"), ("paid",)), OK),
    # The log says the account was 111111, and this change starts from another one.
    ((*BEGIN, ("changed", "account", "999999", "222222", "Ada"), ("approved", "Bo")), CHECK),
    # Paid to an account that isn't the one in the record.
    ((*BEGIN, ("paid", "account", "", "333333", "Cem")), STOP),
    ((*BEGIN, ("paid", "account", "", "111 111", "Cem")), OK),
])
def test_what_each_history_means(events, expected):
    assert level(*events) == expected


def test_an_account_that_another_supplier_has():
    events = [*log(*BEGIN), Event(START, "T", "changed", "account", "", "555555"),
              Event(START, "T", "approved"),
              Event(START + timedelta(9), "T", "changed", "account", "555555", "111111"),
              Event(START + timedelta(10), "T", "approved")]
    other, _ = check_records(events)
    assert other.name == "T"
    assert "the new account 111111 also belongs to S" in other.findings[0].text


def test_against_a_plain_replay():
    """5,000 random histories. For each payment, compare what was in the record when it was last
    approved with what was in it when it was paid."""
    rng = random.Random(12)
    stops = 0
    for _ in range(5000):
        events, now = [], {"account": "0" * 6, "email": "a1"}
        for field, value in now.items():
            events.append(("changed", field, "", value, "Ada"))
        events.append(("approved", "Bo"))
        for _ in range(rng.randrange(8)):
            pick = rng.random()
            if pick < 0.5:
                field = rng.choice(["account", "email"])
                new = str(rng.randrange(3)) * 6
                events.append(("changed", field, now[field], new, "Ada"))
                now[field] = new
            else:
                events.append(("approved", "Bo") if pick < 0.7 else ("paid",))
        state, signed, expected = {}, None, False
        for name, *rest in events:
            if name == "changed":
                state[rest[0]] = rest[2]
            elif name == "approved":
                signed = dict(state)
            else:
                expected |= state != signed
        assert (level(*events) == STOP) is expected, events
        stops += expected
    assert 1000 < stops < 4000


def test_rows_in_any_order_and_excel_files(tmp_path):
    lines = SUPPLIERS.read_text(encoding="utf-8").splitlines()
    path = tmp_path / "s.csv"
    head, rows = lines[0], lines[1:]
    rows.sort(key=lambda r: r.split(",")[0], reverse=False)
    path.write_bytes("\n".join([head, *rows]).replace(",", ";").encode("cp1252"))
    levels = {r.name: r.level for r in check_records(read_events(path))}
    assert levels == {r.name: r.level for r in check_records(read_events(SUPPLIERS))}


@pytest.mark.parametrize(("text", "says"), [
    ("date,record\n", "needs the column(s) event"), ("date,record,event\n", "no events"),
    ("date,record,event\n3 May,S,paid\n", "is not a date"),
    ("date,record,event\n2026-01-01,,paid\n", "no record"),
    ("date,record,event\n2026-01-01,S,changed\n", "doesn't say what"),
])
def test_a_bad_file_is_one_sentence(tmp_path, text, says):
    path = tmp_path / "s.csv"
    path.write_text(text)
    got = CliRunner().invoke(main, ["records", str(path)])
    assert got.exit_code == 2 and says in got.output


def test_the_example():
    got = CliRunner().invoke(main, ["records", str(SUPPLIERS), "--all"])
    assert got.exit_code == 1
    assert "6 records: 2 STOP, 2 CHECK, 2 OK" in got.output
    assert "paid on 11 Mar 2026, though the bank account had changed" in got.output
    assert "changed and approved by the same person, Dee" in got.output
