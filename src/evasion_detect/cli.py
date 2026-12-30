import asyncio
import csv
import json
import logging
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from .core.analyzer import EvasionAnalyzer
from .core.brief import generate_brief
from .core.contract import ADDED, REMOVED, compare, mark, read_text
from .core.reasoning import LLMReasoner
from .core.records import CHECK, OK, STOP, check_records, read_events
from .core.scoring import INCOMPLETE
from .sources.cdp import ChromeFetcher
from .sources.histories import (
    ACTIVITY,
    ANNOTATIONS,
    IMAGES,
    FileHistories,
    HistoryError,
    WebHistories,
)

SAMPLES = Path(__file__).parent / "data" / "sample_histories.json"
STYLES = {"HIGH": "bold red", "MEDIUM": "yellow", INCOMPLETE: "magenta", "LOW": "green"}


class ListingsByDefault(click.Group):
    """`tells records` and `tells contract` are commands. Anything else is about listings."""

    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        if not args or args[0] not in {*self.commands, "--help"}:
            args = ["listings", *args]
        return super().parse_args(ctx, args)


@click.group(cls=ListingsByDefault)
def main() -> None:
    """What changed after someone approved it?"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # Windows consoles can't print every character
            stream.reconfigure(errors="replace")


FILE = click.Path(exists=True, dir_okay=False, path_type=Path)


@main.command()
@click.argument("history", type=FILE)
@click.option("--all", "show_all", is_flag=True, help="Also list the records that are fine.")
def records(history: Path, show_all: bool) -> None:
    """Suppliers, customers, prices: was a changed value used that nobody approved?

    HISTORY is a CSV file: date, record, event (approved, changed, withdrawn, or a use such as
    paid), and field, old, new, who. Exits 1 if there is something to stop or check.
    """
    try:
        found = check_records(read_events(history))
    except (OSError, ValueError) as e:
        raise click.UsageError(str(e)) from e
    for record in found:
        if record.level != OK or show_all:
            click.echo(f"{record.level:<6} {record.name}")
            for finding in record.findings:
                click.echo(f"         {finding.text}")
            if not record.findings:
                click.echo("         what is used is what was approved")
    counts = [f"{sum(r.level == level for r in found)} {level}" for level in (STOP, CHECK, OK)]
    click.echo(f"\n{len(found)} records: {', '.join(counts)}")
    sys.exit(any(r.level != OK for r in found))


@main.command()
@click.argument("approved", type=FILE)
@click.argument("signed", type=FILE)
def contract(approved: Path, signed: Path) -> None:
    """Is the contract to be signed the one that was approved?

    Compares the words of two .docx, .txt or .md files. Exits 1 if they differ.
    """
    try:
        before, after = read_text(approved), read_text(signed)
    except (OSError, ValueError) as e:
        raise click.UsageError(str(e)) from e
    found = compare(before.parts, after.parts)
    kind = ""
    for difference in found:
        if difference.kind != kind:
            kind = difference.kind
            count = sum(d.kind == kind for d in found)
            title = f"Sentences {kind}" if kind in (ADDED, REMOVED) else f"Changed: {kind}"
            click.echo(f"{title} ({count})")
        old, new = mark(difference)
        click.echo("".join(f"  {label} {text}\n" for label, text in
                           (("approved:", old), ("now:     ", new)) if text))
    for note in before.notes + after.notes:
        click.echo(f"note: {note}")
    click.echo(f"{len(found)} differences. This is not the text that was approved." if found
               else f"No difference in the words of {len(before.parts)} sentences.")
    sys.exit(bool(found))


@main.command()
@click.argument("products", required=False)
@click.option("--sample", is_flag=True, help="Try it on the invented products that come with it.")
@click.option("--data", type=click.Path(exists=True, dir_okay=False), help="Histories in a file.")
@click.option("--annotations-url", envvar="TELLS_ANNOTATIONS_URL", help="Approval history system.")
@click.option("--images-url", envvar="TELLS_IMAGES_URL", help="Picture history system.")
@click.option("--activity-url", envvar="TELLS_ACTIVITY_URL", help="Activity counts (optional).")
@click.option("--chrome", is_flag=True, help="Ask those systems through your signed-in Chrome.")
@click.option("--chrome-port", default=9222, show_default=True)
@click.option("--days", default=364, show_default=True, type=click.IntRange(1), help="How far back.")
@click.option("--output", "output_dir", type=click.Path(), help="Folder for results.json.")
@click.option("--brief", is_flag=True, help="Also write one report for each product (--output).")
@click.option("--llm", is_flag=True, help="Ask Claude on Amazon Bedrock about MEDIUM cases. Paid.")
@click.option("--verbose", is_flag=True)
def listings(
    products: str | None,
    sample: bool,
    data: str | None,
    annotations_url: str | None,
    images_url: str | None,
    activity_url: str | None,
    chrome: bool,
    chrome_port: int,
    days: int,
    output_dir: str | None,
    brief: bool,
    llm: bool,
    verbose: bool,
) -> None:
    """Look for product listings that were changed after they were approved.

    PRODUCTS is one product ID, a CSV file with a product_id column, or a text file with one ID on
    each line. It can be left out with --sample or --data to check every product there.
    """
    logging.basicConfig(level=logging.INFO if verbose else logging.ERROR)
    if brief and not output_dir:
        raise click.UsageError("--brief needs --output, the folder to write the reports to")

    get = None
    try:
        if sample or data:
            histories: FileHistories | WebHistories = FileHistories(
                SAMPLES if sample else Path(str(data))
            )
        elif annotations_url and images_url:
            get = ChromeFetcher(chrome_port) if chrome else None
            histories = WebHistories(
                {ANNOTATIONS: annotations_url, IMAGES: images_url, ACTIVITY: activity_url or ""},
                get,
            )
        else:
            raise click.UsageError(
                "Say where the histories are: --sample, --data FILE, or both --annotations-url "
                "and --images-url"
            )
        if products:
            product_ids = load_products(products)
        elif isinstance(histories, FileHistories):
            product_ids = list(histories.products)
        else:
            raise click.UsageError("Say which products to check")
    except HistoryError as e:
        raise click.ClickException(str(e)) from e
    if not product_ids:
        raise click.ClickException("No product IDs found in the input")

    reasoner = make_reasoner() if llm else None
    results = asyncio.run(run(histories, product_ids, days, reasoner, get))
    print_summary(results)

    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        text = json.dumps(results, indent=2, ensure_ascii=False)
        (out / "results.json").write_text(text, encoding="utf-8")
        click.echo(f"\nResults: {out / 'results.json'}")
        if brief:
            for r in results:
                generate_brief(r, out / "briefs")
            click.echo(f"Briefs: {out / 'briefs'}")

    if all(r["sources_responded"] == 0 for r in results):
        raise click.ClickException("None of the products could be checked")


def make_reasoner() -> LLMReasoner:
    try:
        return LLMReasoner()
    except ImportError as e:
        raise click.ClickException('--llm needs one more package: pip install -e ".[ai]"') from e


async def run(histories, product_ids, days, reasoner, get) -> list[dict]:
    try:
        analyzer = EvasionAnalyzer(histories, analysis_days=days, reasoner=reasoner)
        return await analyzer.analyze_batch(product_ids)
    finally:
        if get:
            await get.close()


def load_products(given: str) -> list[str]:
    path = Path(given)
    if not path.is_file():
        if path.suffix.lower() in (".csv", ".txt"):
            raise click.ClickException(f"There is no file called {given}")
        return [given]

    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")  # what Excel writes on Windows
    if path.suffix.lower() == ".csv":
        first = text.split("\n", 1)[0]
        delimiter = ";" if first.count(";") > first.count(",") else ","
        rows = list(csv.DictReader(text.splitlines(), delimiter=delimiter))
        names = {(name or "").strip().lower(): name for name in (rows[0] if rows else {})}
        column = next((names[n] for n in ("product_id", "id", "sku") if n in names), None)
        if rows and column is None:
            raise click.ClickException("The CSV file needs a column named product_id, id or sku")
        found = [(row.get(column) or "").strip() for row in rows]
    else:
        found = [line.strip() for line in text.splitlines()]
    return list(dict.fromkeys(p for p in found if p))  # each product once


def print_summary(results: list[dict]) -> None:
    console = Console()
    table = Table(title="Evasion Analysis Results")
    table.add_column("Product", style="cyan")
    table.add_column("Score", justify="right")
    table.add_column("Level")
    table.add_column("What was found")
    if any(r["llm_reasoning"] for r in results):
        table.add_column("AI")

    for r in results:
        found = [s["summary"] for s in r["signals"] if s["score"] > 0]
        found += [r["timing"]] if r["timing"] else []
        found += [f"{name} not read: {why}" for name, why in r["sources_failed"].items()]
        row = [
            escape(r["product_id"]),
            f"{r['confidence']:.0f}",
            f"[{STYLES[r['level']]}]{r['level']}[/]",
            escape("; ".join(found) or "nothing suspicious"),
        ]
        if len(table.columns) > 4:
            row.append(escape((r["llm_reasoning"] or {}).get("verdict", "-")))
        table.add_row(*row)
    console.print(table)

    counts = [f"{sum(r['level'] == level for r in results)} {level}" for level in STYLES]
    console.print(f"\n{len(results)} analyzed: {', '.join(counts)}", highlight=False)


if __name__ == "__main__":
    main()
