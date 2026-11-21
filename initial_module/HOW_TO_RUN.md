# How to run the Initial Module (quick guide)

## 1. Open a terminal in the project folder

```
cd "D:\NUST SEMESTERS STUFF\FYP Agento PM"
venv\Scripts\activate
cd initial_module
```

## 2. Run it

| Command | What it does | Time |
|---|---|---|
| `python selftest.py` | Checks every module, PASS/FAIL (no AI quota used) | ~15 s |
| `python main.py --fresh` | Full pipeline on the built-in sample data | ~40 s |
| `python main.py --feedback data/feedback_next_month.csv` | Second run: shows the Precedent Engine remembering run 1 | ~40 s |

Demo order: **selftest → main.py --fresh → main.py --feedback data/feedback_next_month.csv**

## 3. What you will see in the terminal

Everything is printed in the terminal, stage by stage:

1. **Stage 1:** rows read, attack rows **BLOCKED**, personal data **MASKED**.
2. **Stage 2:** the ranked backlog table (themes, usage label, RICE, priority, confidence).
3. **Stage 3:** for each theme: Confidence Ledger, precedent alert, which AI key wrote it, citation check, the epic and stories with story points.
4. **Stage 4:** the program **stops and asks you** for each theme:
   - `a` = approve
   - `r` = reject (then type a reason)
   - `d` = defer
5. **Stage 5:** what was published (approved only) and how many decisions were saved to memory.
6. **DONE:** how many AI calls were answered, which keys were used, and the list of files written.

## 4. Data: built in, or your own

**Built in (nothing to do).** With no arguments it uses the sample files already in `data/`:

- `data/feedback.csv`: 42 customer feedback rows
- `data/feedback_next_month.csv`: 20 rows for the second run
- `data/usage.csv`: how much each feature is used

**Your own data.** Give the file path:

```
python main.py --feedback "C:\path\my_feedback.csv" --usage "C:\path\my_usage.csv"
python main.py --feedback my_feedback.csv --usage none          # no usage file
```

- **Feedback file:** a CSV with a column named `text`, `feedback`, `comment`, `review`, `body` or `message` (optional `id` and `source` columns). It can also be a `.txt` file with one piece of feedback per line.
- **Usage file:** a CSV with the columns `feature`, `keywords`, `monthly_events`.
- **Size:** keep it small (20 to 100 rows) so the demo stays fast.

## 5. Where the results go

- Every run saves its files to `outputs/<run id>/` (PRDs, tickets, backlog, summary).
- Past decisions are saved in `memory/precedents.json`; `--fresh` clears them.
- Saved proof runs are in `proof/`.

## 6. Useful options

| Option | Effect |
|---|---|
| `--auto` | Approve everything without asking |
| `--focus impact` | Rank by impact (also `reach` or `quick_wins`) |
| `--offline` | Run without the AI (use this if the internet or Groq is down) |
| `--fresh` | Forget past decisions |

The AI uses the Groq keys in the project's `.env`. If one key runs out, the next key answers automatically.
