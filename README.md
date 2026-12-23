# Foresight

Give it past records where you know what happened. It learns from them and scores your new
records, so you know which ones to work first.

It is a skill for Claude Code. You chat, and everything runs on your own computer.

## What you get

For every new record: a chance from 0 to 100%, a band and the main reasons.

**The example below is from a debt collection dataset**, where the question is "how likely is this
account to pay?". The accounts are made up.

| Account | Chance | Band | Main reasons |
|---|---|---|---|
| C001296 | 73% | High | Reached 3 times in 30 days · 1 promise kept |
| C000297 | 19% | Medium | Reached 3 times in 30 days · 5 payments in the last year |
| C001481 | 3% | Very low | 183 days past due · no payments in 90 days |

Collections is only the example. It works the same way for any "how likely is this to happen?"
question, with your own columns:

| Your records | The question |
|---|---|
| Accounts in collections | How likely is this account to pay? |
| Sales leads | How likely is this lead to become a customer? |
| Customers | How likely is this customer to leave? |
| Loan applications | How likely is this loan to go unpaid? |

## Install

In Claude Code, type:

```
/plugin marketplace add noorsy/foresight
/plugin install foresight@foresight
```

You also need [uv](https://docs.astral.sh/uv/). On a Mac, run `brew install libomp` once.

## Use it

Type `/foresight:foresight`, or just ask in your own words. There are three steps.

**1. Set up your training data.** This is your file of past records, where you already know what
happened.

> Set up my training data from ~/Downloads/past_accounts.csv

It asks what the file is and what you want to predict, then suggests a 0 to 10 rating for each
column, which you can change. Then it learns and tests itself: it studies the oldest 80% of your
records, scores the newest 20% without looking at their results, and shows you how close it was.

**2. Score your new records.** These are the records where you do not know the result yet.

> Score the new accounts in ~/Downloads/new_accounts.csv

**3. Keep it learning.** When results come in, add them and it learns again.

> Add ~/Downloads/december_results.csv to my training data and update

The first run downloads about 1 GB of libraries and takes a few minutes.

## Try it with the sample records

The [`samples`](samples) folder has the debt collection example: made-up accounts, no real people.
Your own file does not need these columns.

| File | What it is |
|---|---|
| [`past_accounts.csv`](samples/past_accounts.csv) | 10,000 past accounts, with a `paid` column (1 = paid, 0 = did not) |
| [`new_accounts.csv`](samples/new_accounts.csv) | 1,500 new accounts to score, with no `paid` column |

A few columns from the past accounts:

| account_id | debt_type | balance | dpd | payments_last_90d | promises_kept | paid |
|---|---|---|---|---|---|---|
| A005876 | Utility | 5012.56 | 354 | 0 | 0 | 0 |
| A006555 | Personal loan | 756.96 | 34 | 0 | 0 | 1 |
| A001448 | Personal loan | 119.72 | 65 | 0 | 0 | 0 |

To try it, ask: "Run Foresight on the sample accounts."

## Your own file

A CSV with one row per record.

- **Must have:** a column that says what happened (yes/no or 1/0), and at least 500 records, with
  50 or more of each result.
- **Good to have:** an id column and a date column.
- **Everything else:** optional. More columns and more records usually help.

Names, phone numbers and similar columns can stay in the file. They are left out of the model.

## Keeping it up to date

Each thing you predict gets a folder in `~/foresight-projects/`. Put new results into its
`history` folder, put records to score into `to_score`, and say "update". Scores appear in `scores`.

## Privacy

Your files are read by scripts on your computer. Claude sees the column names and up to 20 sample
rows, unless you tell it to look at the column names only.

## What it cannot do yet

- **It answers "how likely?" questions only.** For example, how likely an account is to pay. It
  cannot yet predict how much they will pay, or choose between several results such as paid in
  full, part paid or refused.
- **It reads tables, not conversations.** It cannot read notes, chat messages or call recordings by
  itself. To use what was said on a call, first add it to your file as a column, for example
  "promised to pay: yes".
- **It has only been tried on made-up data.** Before you rely on it, look at the test it shows you
  on your own records.
- **It does not know your calling rules.** It will score an account that is on a do-not-call list.
  Remove those from the list yourself.

## Other ways to install

```bash
git clone https://github.com/noorsy/foresight ~/.claude/skills/foresight
```

Then start a new session and type `/foresight`. Use one install route, not both.

MIT license. Built on [AutoGluon](https://auto.gluon.ai).
