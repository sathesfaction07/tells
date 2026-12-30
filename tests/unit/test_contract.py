"""`tells contract`: is the text to be signed the one that was approved?"""

import random
import zipfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from evasion_detect.cli import main
from evasion_detect.core.contract import (
    ADDED,
    MEANING,
    NUMBER,
    REMOVED,
    WORDING,
    compare,
    read_text,
)

EXAMPLES = Path(__file__).parents[2] / "examples"
APPROVED, SIGNED = EXAMPLES / "contract-approved.md", EXAMPLES / "contract-to-sign.md"
NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def kinds(before, after):
    return [d.kind for d in compare([before], [after])]


@pytest.mark.parametrize(("before", "after", "expected"), [
    ("Paid within 30 days.", "Paid within 60 days.", [NUMBER]),
    ("Paid within thirty days.", "Paid within sixty days.", [NUMBER]),
    ("The price is 1,200 euros.", "The price is 12.00 euros.", [NUMBER]),
    ("The buyer is liable.", "The buyer is not liable.", [MEANING]),
    ("The buyer shall pay.", "The buyer may pay.", [MEANING]),
    ("Damage by its staff.", "Damage by its staff, up to the full price.", [MEANING]),
    ("They bring materials.", "They supply materials.", [WORDING]),
    ("The buyer\u2019s \u201cown\u201d  cost \u2013 always.", "The buyer's \"own\" cost - always.",
     []),
    ("It ends in May.", "Nothing here is alike", [REMOVED, ADDED]),
])
def test_kinds(before, after, expected):
    assert sorted(kinds(before, after)) == sorted(expected)


def test_no_single_change_gets_past():
    """2,000 random edits, each of one word, in a contract of 16 sentences."""
    rng = random.Random(13)
    parts = read_text(APPROVED).parts
    for _ in range(2000):
        after = list(parts)
        i = rng.randrange(len(after))
        words = after[i].split()
        k, edit = rng.randrange(len(words)), rng.randrange(4)
        if edit == 0:
            words[k] = "changed"
        elif edit == 1:
            words.insert(k, "not")
        elif edit == 2 and len(words) > 1:
            del words[k]
        else:
            after.insert(i, "A new sentence.")
        after[after.index(parts[i])] = " ".join(words)
        found = compare(parts, after)
        assert found, (parts[i], words)
        assert len(found) <= 3


def word_file(path, body, footnote=""):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {NS}><w:body>{body}</w:body></w:document>")
        if footnote:
            z.writestr("word/footnotes.xml", f"<w:footnotes {NS}><w:footnote><w:p><w:r><w:t>"
                                             f"{footnote}</w:t></w:r></w:p></w:footnote>"
                                             "</w:footnotes>")
    return path


def p(text):
    return f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"


def test_word_files_with_tables_footnotes_and_tracked_changes(tmp_path):
    table = f"<w:tbl><w:tr><w:tc>{p('Fee')}</w:tc><w:tc>{p('40 euros')}</w:tc></w:tr></w:tbl>"
    a = word_file(tmp_path / "a.docx", p("Hello there.") + table, "Before tax.")
    tracked = ("<w:p><w:r><w:t>Hello </w:t></w:r><w:del><w:r><w:delText>there</w:delText></w:r>"
               "</w:del><w:ins><w:r><w:t>you</w:t></w:r></w:ins><w:r><w:t>.</w:t></w:r></w:p>")
    b = word_file(tmp_path / "b.docx", tracked + table.replace("40", "45"), "After tax.")
    found = {d.after for d in compare(read_text(a).parts, read_text(b).parts)}
    assert found == {"Hello you.", "45 euros", "After tax."}
    assert "tracked changes" in read_text(b).notes[0]
    assert compare(read_text(a).parts, read_text(a).parts) == []


def test_the_command(tmp_path):
    run = CliRunner().invoke
    got = run(main, ["contract", str(APPROVED), str(SIGNED)])
    assert got.exit_code == 1
    assert "within [60] days" in got.output and "within [30] days" in got.output
    assert "[Either side]" in got.output and "Sentences removed (1)" in got.output
    assert "6 differences. This is not the text that was approved." in got.output
    got = run(main, ["contract", str(APPROVED), str(APPROVED)])
    assert got.exit_code == 0 and "No difference in the words" in got.output
    (tmp_path / "x.docx").write_bytes(b"no")
    (tmp_path / "x.pdf").write_bytes(b"no")
    (tmp_path / "x.txt").write_bytes(b"")
    for name in ("x.docx", "x.pdf", "x.txt"):
        assert run(main, ["contract", str(APPROVED), str(tmp_path / name)]).exit_code == 2
