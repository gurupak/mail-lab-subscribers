# Mail-Lab

Mail-Lab is a Python command-line tool, built with [uv](https://docs.astral.sh/uv/), that runs one newsletter, PROCARMA Club, from start to finish. It reads and checks the subscriber list, checks each issue against six written email rules, and sends it to a practice mail server.

## What it does

| Command | What it does |
|---|---|
| `subscribers` | Reads `data/subscribers.csv` through a model, counts subscribers by group, and reports every bad row with its row number, with no traceback. |
| `import` | Reads a sign-up file and says, row by row, whether each one is accepted or rejected, and why. |
| `check` | Checks an issue against [`docs/email-rules.md`](docs/email-rules.md): subject and preview length, greeting, one main link, footer, and banned words. |
| `next-send` | Works out the next send date from the run date. |
| `send` / `send-one` | Sends an issue with httpx, to localhost only. It limits how many go at once, gives every email an Idempotency-Key so a retry never sends twice, and retries only a 500, a 429 or no answer, up to 3 tries in all. A 401 or 403 stops the whole send; any other single failure doesn't. `--dry-run` writes `outbox/plan.json` instead. |
| `report` | Sums up what was sent, from `outbox/sent.json`. |
| `guard` | A Claude Code hook that blocks risky tool calls. |

## Run it

```bash
uv run maillab subscribers
uv run maillab check issues/issue-01.md
uv run maillab send issues/issue-01.md --dry-run
```

Sending reads `RESEND_API_URL` and `RESEND_API_KEY` from the environment, and only works against localhost.

## How it was built

Behaviour first. Every rule started as a failing pytest test with expected answers chosen by a person, and code came after. There are 141 tests, pyright passes clean, and there is one module per job in `src/maillab`: `subscribers`, `dates`, `issue`, `checks`, `outbox`, `mailer`, `commands`.

Every change came in through a pull request. The `checks` workflow runs `uv run pytest`, `uv run pyright` and `uv run maillab check` on every pull request, and main is protected so nothing merges without them.

```bash
uv run pytest
uv run pyright
```
