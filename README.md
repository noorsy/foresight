# Foresight

A Claude Code skill that scores new records by learning from past ones. Give it past records where
you know what happened, and it gives every new record a chance from 0 to 100%, a band (High, Medium,
Low, Very low) and the main reasons behind the score.

Examples: how likely each account is to pay, each lead to convert, each customer to leave.

| Account | Chance | Band | Main reasons |
|---|---|---|---|
| C001296 | 73% | High | Reached 3 times in 30 days · 1 promise kept |
| C000297 | 19% | Medium | Reached 3 times in 30 days · 5 payments in the last year |
| C001481 | 3% | Very low | 183 days past due · no payments in 90 days |

You chat; the work runs on your own machine with [AutoGluon](https://auto.gluon.ai). Your data files
are read by local scripts, not sent through the chat. Claude looks at the column names and up to 20
sample rows unless you tell it not to.

## What it does

1. Asks what your file is and what you want to predict.
2. Checks that the outcome is in the file and that there is enough history.
3. Suggests a 0 to 10 rating for each column and lets you change it. 0 leaves a column out.
4. Trains on the oldest 80% of records and tests on the newest 20%, with their outcome hidden.
5. Reports how the scores compare with what really happened.
6. Scores your new records, best first: chance, band, main reasons.
7. Keeps learning. Drop new results into a folder and say "update".

## Install

Needs [uv](https://docs.astral.sh/uv/) and Claude Code. On a Mac, also `brew install libomp`.

```bash
git clone https://github.com/noorsy/foresight ~/.claude/skills/foresight
```

Start a new Claude Code session and type `/foresight`. The first run downloads the libraries
(about 1 GB) and takes a few minutes.

## Where your files go

Each thing you predict gets a folder under `~/foresight-projects/<name>/`:

| Folder | Contents |
|---|---|
| `history/` | CSV files of past records with the outcome |
| `to_score/` | CSV files of records without the outcome |
| `scores/` | One scores file per file in `to_score/` |
| `models/` | Model versions |

## Your file

A CSV with one row per record. It needs a column saying whether the outcome happened (yes/no, 1/0) and at least 500 records, with 50
or more of each result. An id column and a date column are recommended. Everything else is optional.

## Try it with made-up data

```bash
cd ~/.claude/skills/foresight
uv run python sample/make.py
```

This writes made-up debt collection files to `sample/data/`. Give `/foresight` the path to
`history.csv`.

## Limits

- The thing you predict must be something that either happened or did not (paid, converted, left).
  Amounts and multi-way categories are not supported yet.
- Text and audio must be turned into columns first.
- Expected value is for ordering records, not a forecast of money.
- It has been tried on made-up data only. Check the exam result on your own data before relying on it.
- It does not apply contact rules such as do-not-call lists.

## Without the chat

```bash
uv run python tools/update.py --help
```

## License

MIT
