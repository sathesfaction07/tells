"""What changed after someone approved it? For texts: the contract that was approved, and the one
that came back to be signed.

Every difference in the words is reported. The ones that change a number, a date or a word such as
"not" come first, because they are easy to read over. The order is no judgement: any of them can
matter, and a person has to read them all.
"""

import re
import unicodedata
import zipfile
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TURNS = set("""no not never none neither nor without unless except only if or and may must shall
should will cannot can't won't either both all any each before after until within exclusive
including excluding up least most more less than limited maximum minimum unlimited sole""".split())
NUMBER_WORDS = set("""one two three four five six seven eight nine ten eleven twelve fifteen twenty
thirty forty fifty sixty ninety hundred thousand million half double twice daily weekly monthly
quarterly yearly annually""".split())

NUMBER, MEANING, ADDED, REMOVED, WORDING = (
    "a number, date or amount", "a word that can turn the meaning", "added", "removed",
    "other words",
)
ORDER = [NUMBER, MEANING, ADDED, REMOVED, WORDING]


@dataclass
class Difference:
    kind: str
    before: str
    after: str


@dataclass
class Text:
    parts: list[str]
    notes: list[str]


def read_text(path: Path) -> Text:
    kind = path.suffix.lower()
    if kind == ".docx":
        lines, notes = _read_word(path)
    elif kind in (".txt", ".md"):
        raw = path.read_bytes()
        try:
            lines = raw.decode("utf-8-sig").split("\n\n")
        except UnicodeDecodeError:
            lines = raw.decode("cp1252", errors="replace").split("\n\n")
        notes = []
    else:
        raise ValueError(f"{path.name}: only .docx, .txt and .md files can be read")
    parts = [s for line in lines for s in _sentences(line)]
    if not parts:
        raise ValueError(f"{path.name}: no text in it")
    return Text(parts, notes)


def _read_word(path: Path) -> tuple[list[str], list[str]]:
    lines, notes = [], []
    try:
        with zipfile.ZipFile(path) as package:
            names = [n for n in package.namelist() if re.fullmatch(
                r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml", n)]
            for name in sorted(names, key=lambda n: (n != "word/document.xml", n)):
                root = ElementTree.fromstring(package.read(name))
                for p in root.iter(f"{W}p"):
                    text = "".join(
                        (t.text or "") if t.tag == f"{W}t" else " "
                        for t in p.iter() if t.tag in (f"{W}t", f"{W}tab", f"{W}br")
                    )
                    lines.append(text)
                if root.find(f".//{W}ins") is not None or root.find(f".//{W}del") is not None:
                    notes.append(f"{path.name} has tracked changes nobody has accepted yet. It is "
                                 "read as if they were accepted")
                if root.find(f".//{W}drawing") is not None:
                    notes.append(f"{path.name} has pictures or text boxes. A picture of a text "
                                 "is not read")
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError):
        raise ValueError(f"{path.name} is not a Word file that can be read") from None
    if not names:
        raise ValueError(f"{path.name} is not a Word file that can be read")
    return lines, list(dict.fromkeys(notes))


def _sentences(text: str) -> list[str]:
    text = " ".join(text.split())
    # Not after "No." or "e.g.": a piece too many does no harm, it only reads worse.
    found = re.split(r"(?<=[.!?;:])\s+(?=[\"'(\u201c]?[A-Z0-9])", text)
    return [s for s in found if s.strip()]


def _plain(text: str) -> str:
    """Quotes, dashes and spaces come in many shapes that mean the same."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub("[\u2018\u2019\u201a\u2032]", "'", text)
    text = re.sub("[\u201c\u201d\u201e\u2033]", '"', text)
    text = re.sub("[\u2010-\u2015\u2212]", "-", text)
    text = re.sub("[\u200b-\u200f\u00ad\ufeff]", "", text)
    return " ".join(text.split())


def _words(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,:/\-]\d+)*|[^\W\d_]+(?:'[^\W\d_]+)?|[^\w\s]", _plain(text))


def _kind(before: str, after: str) -> str:
    a, b = _words(before), _words(after)
    changed = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            changed += a[i1:i2] + b[j1:j2]
    if any(w[0].isdigit() or w.lower() in NUMBER_WORDS for w in changed):
        return NUMBER
    return MEANING if any(w.lower() in TURNS for w in changed) else WORDING


def compare(before: list[str], after: list[str]) -> list[Difference]:
    a, b = [_plain(s) for s in before], [_plain(s) for s in after]
    found = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        old, new = list(range(i1, i2)), list(range(j1, j2))
        pairs = sorted(
            ((SequenceMatcher(None, _words(a[i]), _words(b[j]), autojunk=False).ratio(), i, j)
             for i in old for j in new), reverse=True,
        )
        for likeness, i, j in pairs:
            if likeness >= 0.5 and i in old and j in new:
                old.remove(i)
                new.remove(j)
                if a[i] != b[j]:
                    found.append((i, Difference(_kind(a[i], b[j]), before[i], after[j])))
        found += [(i, Difference(REMOVED, before[i], "")) for i in old]
        found += [(i1, Difference(ADDED, "", after[j])) for j in new]
    found.sort(key=lambda f: (ORDER.index(f[1].kind), f[0]))
    return [d for _, d in found]


def mark(difference: Difference) -> tuple[str, str]:
    """Both sentences, with [brackets] around what differs."""
    if not difference.before or not difference.after:
        return difference.before, difference.after
    a, b = difference.before.split(), difference.after.split()
    left, right = [], []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        x, y = " ".join(a[i1:i2]), " ".join(b[j1:j2])
        if op == "equal":
            left.append(x)
            right.append(y)
        else:
            left += [f"[{x}]"] if x else []
            right += [f"[{y}]"] if y else []
    return " ".join(left), " ".join(right)
