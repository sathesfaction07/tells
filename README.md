# Tells

Tells looks for product listings that were changed after they were approved. It puts two separate records side by side, what reviewers decided and how the pictures changed, gives each listing a score, and writes a short report for the person who will look into it. It accuses nobody and changes nothing.

---

## The Problem

A shop checks a listing and approves it. Later the seller swaps the pictures for something that would not have passed. Each step looks innocent alone: pictures get updated every day, and approvals are sometimes taken back. Only the order gives it away: approved, then swapped, then caught.

That order is hard to see, because decisions and pictures are usually kept in different systems. Someone has to open both and compare dates by hand.

---

## See it work

Three products, and what their history says about them.

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/demo/demo-dark-narrow.svg">
  <source media="(max-width: 600px)" srcset="docs/demo/demo-light-narrow.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/demo/demo-dark-wide.svg">
  <img src="docs/demo/demo-light-wide.svg" width="860" alt="Tells demo: spotting products that change after they are approved. The same scenes are written out below.">
</picture>

<details>
<summary>Read the demo as text</summary>

**1. Approved, then swapped.** Listing one: Approved. Then the pictures changed.

- *What happened:* Two photos replaced with different ones. One added after approval. Approval later taken back.
- *What Tells says:* Puts the separate records together. 89 out of 100. “pictures changed 8 days after approval, then the approval was taken back”. **✓ High. Worth investigating.**

**2. An honest update.** Listing two: Approved. Then one picture changed.

- *What happened:* The same photo, a little sharper.
- *What Tells says:* 0 out of 100. “No suspicious image swaps”. **✓ Low. Left alone.**

**3. Mixed evidence.** Listing three: One picture swapped, and two teams disagree.

- *What happened:* One photo replaced with a different one. One team approved it, another objected.
- *What Tells says:* 45 out of 100. “1x team conflict” and “1x full swap”. **✓ Medium. Only here can the AI be asked for a second view.**

Each change looks innocent alone. Together they tell a story. The scores come from the real program. The three histories are invented, and no AI was used.

The scores come from the real program: [run it yourself](docs/demo/run.py). The histories are invented. The AI's second view is optional and was not used here.

</details>

---

## Try It

You need Python 3.11 or newer. This uses five invented listings, and nothing leaves your computer.

```bash
git clone https://github.com/sathesfaction07/tells
cd tells
python -m venv .venv
.venv/Scripts/activate        # on Mac and Linux: source .venv/bin/activate
pip install -e .

tells --sample
tells --sample --output results --brief     # also writes a report for each listing
```

---

## How It Works

**What reviewers decided.** Points for an approval that was later taken back (50), two teams disagreeing (30), and a restriction lifted a second time or more (25 each). One lifted restriction is a mistake being put right, so it counts for nothing.

**How the pictures changed.** Points for a picture replaced by an unrelated one (30), pictures added after approval (25), a clearly different main photo (20), and a replacement nobody compared (10). A sharper or cropped copy counts for nothing.

**The order.** 15 points more if the pictures changed within 30 days after an approval that still stood, and another 10 if that approval was then taken back.

**Activity (optional).** Up to 10 points more for an unusually busy last period, but only if there is other evidence.

```
score = decisions × 0.6 + pictures × 0.4 + order + activity        (at most 100)
```

| Score | Level | Meaning |
|:--|:--|:--|
| 70 or more | HIGH | Worth investigating |
| 40 to 69 | MEDIUM | Worth a look |
| under 40 | LOW | Nothing much found |
| under 40, but a record could not be read | INCOMPLETE | Not checked properly. Try again |

A system that is down never makes a listing look clean.

---

## How Good Is It?

It was tried on 26 invented histories ([see them](tests/data/labelled_histories.json)). The points were settled on 12 of them. The other 14 were written afterwards and scored once: **13 of 14 were right**. The miss is an honest rebrand, with six new photos at once, that came out MEDIUM.

The same author wrote the rules and the histories, and no real listings were used. So this shows that the rules do what they are meant to, not how often they would be right in a real shop. The points and levels are judgement, not something learned from data.

---

## Using It on Your Own Data

**From a file.** One JSON file, with an entry for each product, like the [sample file](src/evasion_detect/data/sample_histories.json):

```json
{
  "SKU-1": {
    "transitions": [{"date": "2026-03-01", "from_status": "pending", "to_status": "approved"}],
    "changes": [{"date": "2026-03-08", "type": "replaced", "similarity": 0.12, "slot": 0}],
    "history": [{"count": 4}, {"count": 5}, {"count": 4}, {"count": 6}]
  }
}
```

```bash
tells --data histories.json
tells SKU-1 --data histories.json
tells products.csv --data histories.json      # a product_id, id or sku column
```

`similarity` runs from 0 (unrelated pictures) to 1 (the same picture). Tells doesn't compare pictures itself; your system has to supply this number.

**From two systems on the web.**

```bash
tells products.csv --annotations-url https://reviews.example --images-url https://pictures.example
```

Tells asks for `/annotations/<id>/history` and `/images/<id>/changes`, and expects `{"transitions": [...]}` and `{"changes": [...]}`. `--activity-url` is optional and is asked for `/events/<id>/history`.

**Through a Chrome where you are signed in.** If those systems need a sign-in, start a separate Chrome, sign in there, and leave a tab open on each system:

```bash
google-chrome --remote-debugging-port=9222 --user-data-dir=./tells-chrome
# on Windows:
# "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir=%TEMP%\tells-chrome

tells products.csv --chrome --annotations-url https://reviews.example --images-url https://pictures.example
```

Tells asks the open tab to fetch the data, so your sign-in is used and Tells never sees a password. It opens and clicks nothing. While Chrome runs like this, any program on your computer can control it, so close it afterwards.

**A second opinion from an AI.** With `--llm`, listings at MEDIUM are sent to Claude on Amazon Bedrock, which costs money on your AWS account. It gets the scores, the summaries and the dates, not the pictures. "Evasive" moves a listing to HIGH and "legitimate" to LOW, unless a record was missing. The report shows both levels. It needs `pip install -e ".[ai]"` and AWS credentials.

---

## Limits

- **The AI option has not been run for real** in this project, and its judgement has not been measured. The tests use a stand-in.
- **The Chrome option** was tried with real Chrome on a small test site with a sign-in, not on a real company system.
- An honest rebrand can look the same as a swap. That is why a person decides.
- It sees only pictures and decisions, not changes to the text or price.
- Changes without a date still count, but can't be placed in order.

---

## Tests

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

121 tests. None needs the internet, Chrome or AWS.

---

## Choices

**Points for each kind of event, not a share of all events.** With a share, a seller could hide one swap behind many harmless changes. An early version had that flaw.

**A quiet record never lowers the score.** Finding nothing in the decisions doesn't make eight swapped pictures less strange.

**Fixed points instead of a trained model.** Anyone can see why a listing scored what it did, and change the numbers in [one file](src/evasion_detect/core/scoring.py). A trained model would need many confirmed cases, which this project doesn't have.

**The AI only sees the middle.** HIGH needs a person anyway and LOW has too little to reason about, so paying for an opinion makes sense only in between.

**Chrome's own connection instead of a browser robot.** See [the decision record](docs/adr/001-cdp-over-playwright.md). [ARCHITECTURE.md](ARCHITECTURE.md) shows how the parts fit together.
