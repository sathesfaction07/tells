# Tells

**What changed after someone approved it?**

A supplier's bank details are approved. Weeks later somebody changes the account number, and the next invoice is paid to a stranger. A contract is approved, and the version that comes back for signing says 30 days instead of 60. A shop approves a product, and the seller swaps the pictures.

Each step looks innocent alone. Records are updated every day. Only the order gives it away: approved, then changed, then used. Changed bank details are one of the best-known kinds of payment fraud.

Tells puts the steps in order and shows what was used without approval. It accuses nobody and changes nothing.

| You have | Command |
|:--|:--|
| the history of suppliers, customers or prices | `tells records history.csv` |
| the approved contract and the one to be signed | `tells contract approved.docx to-sign.docx` |
| product listings with pictures | `tells --data histories.json` |

```bash
git clone https://github.com/sathesfaction07/tells && cd tells
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -e .

tells records examples/suppliers.csv
tells contract examples/contract-approved.md examples/contract-to-sign.md
tells --sample
```

Nothing leaves your computer. All examples are invented.

---

## Suppliers and other records

```
STOP   Nordlys Cleaning
         paid on 11 Mar 2026, though the bank account had changed and nobody approved it: NO83 3000 1234 567 became NO12 9000 7654 321 on 10 Mar 2026, by Dee
         bank account was changed back on 13 Mar 2026, after it had been used
CHECK  Castle Catering
         bank account changed and approved by the same person, Dee, on 1 Mar 2026
CHECK  Delta Couriers
         phone changed on 4 May 2026, after the approval on 6 Feb 2026, and not approved again: 555 0100 became 555 0199
```

Someone who looks at Nordlys today sees the right account. Only the history shows that one payment went somewhere else.

There are no points here. Every line is a fact from the history.

| Result | When |
|:--|:--|
| **STOP** | a changed value was used and nobody had approved it, or the approval had been withdrawn, or the payment went to another account than the one in the record |
| **CHECK** | changed after approval and not used yet; approved by the person who made the change; an account that another supplier also has; a gap in the history; used and never approved |
| **OK** | what is used is what was approved |

The history is a CSV file with the columns `date`, `record` and `event`, and if you have them `field`, `old`, `new` and `who`. The events are `approved`, `changed` and `withdrawn`. Any other word, such as `paid`, counts as a use. If your payments name the account, put it in `field` and `new`, and it is compared with the record.

## Contracts

```
Changed: a number, date or amount (3)
  approved: Invoices are paid within [60] days.
  now:      Invoices are paid within [30] days.
  ...
Changed: a word that can turn the meaning (1)
  approved: [Either side] may end the contract with a notice of 3 months.
  now:      [The provider] may end the contract with a notice of 3 months.

Sentences removed (1)
  approved: The customer may end it at once if the provider misses more than five days in a month.
  ...
6 differences. This is not the text that was approved.
```

It reads Word files, with their tables, footnotes, headers and tracked changes, and `.txt` and `.md` files. Every difference in the words is shown. Numbers and words like "not" come first because they are easy to read over. The order is not advice: a person has to read them all, and it doesn't know the law.

---

# Product listings

This is where the project began: a shop checks a listing and approves it, and later the seller swaps the pictures for something that would not have passed. Decisions and pictures are usually kept in different systems. Tells puts the two side by side, gives each listing a score, and writes a short report for the person who will look into it.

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

```bash
tells --sample                              # five invented listings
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

- **`records` believes the history.** A change that was never written down can only be noticed if the next entry doesn't fit, or if the payment names its account.
- **An approval counts for the whole record.** If your system approves single fields, give each field its own record name.
- **`contract` compares words.** It can't see a changed picture, a scanned page, or formatting such as text struck out by hand. PDF files are not read.
- No real supplier list or contract was used. The rules were checked on 5,000 random histories against a second, simpler way to work out the same thing, and on 2,000 random edits of a contract, each of which was found.
- **The AI option has not been run for real** in this project, and its judgement has not been measured. The tests use a stand-in.
- **The Chrome option** was tried with real Chrome on a small test site with a sign-in, not on a real company system.
- An honest rebrand can look the same as a swap. That is why a person decides.
- For listings it sees only pictures and decisions, not changes to the text or price.
- Changes without a date still count, but can't be placed in order.

---

## Tests

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

158 tests. None needs the internet, Chrome or AWS.

---

## Choices

**Points for each kind of event, not a share of all events.** With a share, a seller could hide one swap behind many harmless changes. An early version had that flaw.

**A quiet record never lowers the score.** Finding nothing in the decisions doesn't make eight swapped pictures less strange.

**Fixed points instead of a trained model.** Anyone can see why a listing scored what it did, and change the numbers in [one file](src/evasion_detect/core/scoring.py). A trained model would need many confirmed cases, which this project doesn't have.

**The AI only sees the middle.** HIGH needs a person anyway and LOW has too little to reason about, so paying for an opinion makes sense only in between.

**Chrome's own connection instead of a browser robot.** See [the decision record](docs/adr/001-cdp-over-playwright.md). [ARCHITECTURE.md](ARCHITECTURE.md) shows how the parts fit together.
