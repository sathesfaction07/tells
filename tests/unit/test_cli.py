"""The `tells` command from start to finish, on histories in files."""

import json

import pytest
from click.testing import CliRunner

from evasion_detect import cli


def tells(*args):
    return CliRunner().invoke(cli.main, [str(a) for a in args])


@pytest.fixture
def data(tmp_path):
    path = tmp_path / "histories.json"
    clean = {"transitions": [], "changes": [], "history": []}
    path.write_text(json.dumps({"SKU-1": clean, "SKU-2": clean}), encoding="utf-8")
    return path


def checked(result, out):
    assert result.exit_code == 0, result.output
    return [r["product_id"] for r in json.loads((out / "results.json").read_text("utf-8"))]


def test_the_sample_works_out_of_the_box():
    result = tells("--sample")
    assert result.exit_code == 0, result.output
    assert "5 analyzed: 1 HIGH, 1 MEDIUM, 0 INCOMPLETE, 3 LOW" in result.output


def test_one_product_id(data, tmp_path):
    assert checked(tells("SKU-1", "--data", data, "--output", tmp_path), tmp_path) == ["SKU-1"]


@pytest.mark.parametrize(
    "name, raw",
    [
        ("a.csv", b"product_id,note\nSKU-1,a\nSKU-2,b\n,\n"),
        ("b.csv", b"\xef\xbb\xbfSKU;note\r\nSKU-1;a\r\nSKU-2;b\r\n"),
        ("c.CSV", "id,name\nSKU-1,Café\nSKU-2,x\n".encode("cp1252")),
        ("d.txt", b"SKU-1\n\n SKU-2 \nSKU-1\n"),
    ],
)
def test_lists_of_products(data, tmp_path, name, raw):
    (tmp_path / name).write_bytes(raw)
    result = tells(tmp_path / name, "--data", data, "--output", tmp_path)
    assert checked(result, tmp_path) == ["SKU-1", "SKU-2"]


@pytest.mark.parametrize(
    "args, message",
    [
        (["SKU-1"], "Say where the histories are"),
        (["--annotations-url", "http://a", "--images-url", "http://b"], "Say which products"),
        (["missing.csv", "--sample"], "no file called missing.csv"),
        (["--sample", "--brief"], "--brief needs --output"),
        (["NOPE", "--sample"], "None of the products could be checked"),
    ],
)
def test_mistakes_are_explained_and_not_a_success(args, message):
    result = tells(*args)
    assert result.exit_code != 0
    assert message in result.output


def test_a_csv_without_an_id_column(tmp_path):
    (tmp_path / "x.csv").write_text("name\nLamp\n", encoding="utf-8")
    result = tells(tmp_path / "x.csv", "--sample")
    assert result.exit_code == 1
    assert "product_id, id or sku" in result.output


def test_results_and_briefs(tmp_path):
    result = tells("--sample", "--output", tmp_path, "--brief")
    assert checked(result, tmp_path)[0] == "SAMPLE-SWAPPED"  # the worst first
    assert len(list((tmp_path / "briefs").iterdir())) == 5


def test_an_id_with_brackets_is_shown_as_it_is(tmp_path):
    path = tmp_path / "h.json"
    path.write_text('{"[red]X": {"transitions": [], "changes": [], "history": []}}', "utf-8")
    assert "[red]X" in tells("--data", path).output


def test_the_ai_is_only_asked_with_the_flag(monkeypatch):
    class AI:
        def reason(self, product_id, *args):
            asked.append(product_id)
            return {"verdict": "EVASIVE", "reasoning": "r"}

    asked = []
    monkeypatch.setattr(cli, "LLMReasoner", AI)
    tells("--sample")
    assert asked == []
    result = tells("--sample", "--llm")
    assert asked == ["SAMPLE-DISPUTED"]
    assert "2 HIGH, 0 MEDIUM" in result.output
