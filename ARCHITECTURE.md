# How Tells Is Built

```
product IDs ──► analyzer ──► decisions   (sources/annotations.py) ─┐
                        ├──► pictures    (sources/images.py)      ─┤──► score, level, timeline ──► table, JSON, reports
                        └──► activity    (sources/anomaly.py)     ─┘          │
                                 ▲                                     MEDIUM and --llm:
                    a file, the web, or your Chrome                    ask Claude
                    (sources/histories.py, cdp.py)
```

| File (in `src/evasion_detect/`) | Job |
|:--|:--|
| `cli.py` | Reads the options and product lists, prints the table, writes the files |
| `core/analyzer.py` | Reads all records of a product at the same time, five products at once |
| `core/scoring.py` | Weights and levels |
| `core/timing.py` | Did the pictures change after an approval? |
| `core/reasoning.py` | Asks Claude and checks that the answer makes sense |
| `core/brief.py` | One Markdown report for each product |
| `sources/histories.py` | Gets events from a file or the web, and refuses anything it can't understand |
| `sources/cdp.py` | Fetches through a signed-in Chrome tab |

## From events to a score

1. Events older than `--days` (364 unless you say otherwise) are left out. The rest are put in date order.
2. Each source turns its events into 0 to 100 points and a short summary.
3. `timing.py` looks across both records. For each suspicious picture change it finds the latest approval before it. The change counts if that approval was at most 30 days old and had not been taken back yet.
4. The score is decisions × 0.6 + pictures × 0.4, plus timing, plus a tenth of the activity score. If decisions and pictures found nothing, the score is 0 whatever the activity.
5. The level follows from the score.

With pictures and their timing alone, the most a listing can reach is 55, and with decisions alone 60. HIGH therefore needs evidence from both, with one exception: full points for decisions plus a very busy last period make exactly 70.

## When a record can't be read

Every problem, such as no connection, an error page, a sign-in page or a malformed date, raises `HistoryError`. The analyzer notes which source failed and why, and goes on with the others. The missing part adds no points, so the score can only be too low. That is why a low score then becomes INCOMPLETE instead of LOW, while HIGH and MEDIUM still stand. If nothing could be read for any product, the program ends with an error.

## Unusual activity

The last period is compared with the median of the earlier ones, using the median absolute deviation, so one earlier burst doesn't hide the next. Only rises of three or more count. It needs at least four periods.

## Asking Claude

The model is Claude Haiku 5.5 on Amazon Bedrock. It gets the product ID, scores, summaries and timeline. Its answer must be one of three verdicts; anything else, and any failed call, becomes INCONCLUSIVE with the reason in the report, and the level stays as it was. If a source was missing, the AI can raise a level but not lower it.

## The Chrome connection

`cdp.py` lists the open tabs on `127.0.0.1`, picks one from exactly the same site as the address wanted, and asks it to run a `fetch` that includes your sign-in. Nothing is opened, clicked or changed. If the tab closes, or Chrome refuses, or takes more than 30 seconds, that source counts as failed.
