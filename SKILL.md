---
name: foresight
description: Score new records with the chance (0 to 100%) of an outcome, by learning from past records with a known result (propensity to pay, promise to pay, lead conversion, churn, risk). Use when the user gives a CSV of past records and wants new ones scored, asks "who is most likely to...", says "update <project>", or types /foresight. Asks what the file is and what to predict, checks the outcome is in the file, suggests column ratings, trains with an 80/20 exam, keeps learning from a local folder. Data files never pass through the chat.
trigger: /foresight
---

# Foresight: predict an outcome from past records, by chatting

The user gives a file of past records. You learn from it and score new records. Everything runs on
this machine through the scripts in `${CLAUDE_SKILL_DIR}/tools/` (AutoGluon). That path is the folder
this file is in; if it shows here unreplaced, use the folder holding this SKILL.md. Do not build an app,
a database or a UI. If `${CLAUDE_SKILL_DIR}/tools` is missing, say the skill is not fully installed and stop.
The first run downloads the libraries and can take a few minutes; say so.

## How to talk

Plain words. Say "past records", "outcome", "chance", "exam". Never show raw JSON. Ask one question
at a time and wait for the answer. Short tables are fine.

## Keep data out of the chat

Data files are processed by the scripts, never through your context. Ask for a file path; if the
user pastes data, ask for the path instead. Look at the header and at most 20 rows (`head -21`); if
the user says the file holds personal details, read the header only. Show at most ~10 rows of any
output and point to the file for the rest.

## The conversation, in this order

**1. What is this file?** Look at the header and sample rows, then say in two lines what you think
one row is (an account, a lead, a customer) and ask the user to confirm or correct.

**2. What do they want to predict?** Ask in their words ("who will pay", "who will keep a promise to
pay", "who will convert"). It must be a yes/no result.

**3. Is that outcome in the file?** Find the column that records it and confirm it with the user.
Count the rows that have it and how many are yes and no.
- Not in the file: say so plainly and name what is needed ("I need a column saying whether each
  account paid"). Stop until they provide it. Never invent or guess an outcome.
- Fewer than 500 rows with the outcome, or fewer than 50 of either result: say it is too little and
  ask for more history.
- Otherwise say how many usable records there are, and ask for as much more history as they have.
  More records and more columns both help. Carry on with what is there if they have no more.

**4. Suggested scoring of the columns.** Show one table: every column, your suggested importance
0 to 10, and a one-line reason. Give 0 (left out) to identity columns (name, phone, id), sensitive
ones (age, gender, postcode and the like) and anything recorded after the outcome (it would give the
answer away). Ask the user to change any rating. A rating is what you both expect; 0 means leave it
out; the model then measures the real importance itself, and you show that later next to the
ratings. Also ask which column is the id, which is the date, and what they sort by today (the
baseline to beat).

**5. Set up the project folder.** Pick a short name with the user and use
`~/foresight-projects/<name>/`. Copy (never move) their file into its `history/` folder,
then run the first update:

`uv run --project ${CLAUDE_SKILL_DIR} python ${CLAUDE_SKILL_DIR}/tools/update.py --project ~/foresight-projects/<name> --target <outcome> --id <id> --date <date> --drop <columns rated 0> --baseline <column>:asc|desc [--value <amount column>] [--size <size column for new records>]`

**6. Report the exam.** The oldest 80% of records taught the model. The newest 20% were hidden, then
scored without their outcome, and the scores were compared with what really happened. Report:
- how many payers (or whatever the outcome is) the top 20% by score contains, against their current
  ordering;
- each band: predicted against actual;
- which columns mattered most, next to the ratings from step 4;
- any column the tool left out by itself, and why.
If the exam is weak, say so and say what data would help.

**7. Tell them how it keeps learning.** New records with their outcome go into
`~/foresight-projects/<name>/history/` as CSV files with the same columns (a new export
each week is fine; a record that appears twice keeps its newest row). Then they say "update
<name>" and you run `uv run --project ${CLAUDE_SKILL_DIR} python ${CLAUDE_SKILL_DIR}/tools/update.py --project ~/foresight-projects/<name>`. It trains
again on everything, sits the same kind of exam, and switches to the new model only if it is at
least as good as the one in use. Report which model is in use and why. If the result lists new columns now used, name them and ask
whether any should be left out; if so, run the update again with the full `--drop` list.

**8. Ask for the records to score.** Ask for the file of records where the outcome is not known yet.
Copy it into `to_score/` and run the same update command. Each file gets
`scores/<file>_scores.csv`, best first, with chance, band and main reasons (and expected value when
a size column was set). Show the band counts and the first ~10 rows, and give the file path. If the
tool reports columns missing from the file, tell the user which.

## Later sessions

"Update <name>" or a new file for an existing project: copy it into `history/` (has the outcome) or
`to_score/` (does not), run the update command, report what changed. Settings live in
`project.json` in the project folder; pass a flag again only to change it.

## Best time to contact (optional)

With a log of past contact attempts (hour of attempt, whether someone was reached, joined to the
record's columns), train a second model with
`uv run --project ${CLAUDE_SKILL_DIR} python ${CLAUDE_SKILL_DIR}/tools/train.py --data <attempts> --target <reached column> --date <attempt time> --id <id> --drop <cols> --out ~/foresight-projects/<name>/models/reach`
and score with `uv run --project ${CLAUDE_SKILL_DIR} python ${CLAUDE_SKILL_DIR}/tools/score.py --model <project>/models/<version in use> --data <file> --out <scores.csv> --reach <project>/models/reach`.

## Limits to state when relevant

- Yes/no outcomes only. Text or audio must first be turned into columns.
- Expected value is for ordering, not a forecast of money collected.
- The reasons shown per record are a close guide, not an exact account.
- It does not apply contact rules (do-not-call, call caps).

Sample files, all made up: `${CLAUDE_SKILL_DIR}/samples/past_accounts.csv` (10,000 past debt
collection accounts with a `paid` column) and `${CLAUDE_SKILL_DIR}/samples/new_accounts.csv` (1,500
to score). When the user asks to try the sample, run the full conversation on these, in a project
named `sample-accounts`. For a sample contact log too, run
`uv run --project ${CLAUDE_SKILL_DIR} python ${CLAUDE_SKILL_DIR}/sample/make.py`, which writes
`call_attempts.csv` and more to `${CLAUDE_SKILL_DIR}/sample/data/`.
