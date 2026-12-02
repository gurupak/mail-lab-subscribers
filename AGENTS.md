# AGENTS.md

## Project

Mail-Lab is a command-line tool for one newsletter: PROCARMA Club.
It reads the subscribers, checks an issue, and sends it to a practice mail server.

## Rules

- Use uv for everything: creating the project, adding packages, running code and tests.
- Never use a real person's email address. Use `@example.com` addresses, and `@resend.dev` for practice sends.
- Bad data that a test expects to be rejected may use an address outside @example.com. Say in the test that it's there on purpose.
- Commit and push after every step.
- Every change goes on a branch and arrives as a pull request.
- A pull request shows its evidence: the real output of `uv run pytest`, `uv run pyright` and `uv run maillab check`, pasted into the template.
- The checks must pass before a merge. The `checks` workflow runs them on every pull request, and main is protected so nothing merges without them.
- Before merging, compare the pull request's file list with its description. Every changed file is named, and every number is checked.
- Before merging, check that the test count in the evidence equals the last merged count plus the tests the diff adds, minus the tests it removes.
- Undo a bad merge with a revert pull request, then add the test that would have caught it.
- Never read today's date inside the logic. Pass the run date in. Only the command line may read today's date.
- The key and the address come from the environment. Sending works only against localhost.
- Guards go inside the function that does the risky thing, not only in the command.
- Command-line code goes under `if __name__ == "__main__":`, so importing the file (as the tests do) never runs it.
- One module per job, in `src/maillab`: `subscribers`, `dates`, `issue`, `checks`, `outbox`, `mailer`, `commands`.
- Only the `commands` module prints.
- Pass `Subscriber` and `Issue` objects around, never raw rows or raw text.
- Data from outside goes through the model before any code uses it.
- A file we wrote is outside data once it's on disk. Read it back through the model.
- The model checks that data has the right shape. Rules about meaning, like only @example.com addresses or no future dates, need their own checks and tests.
- Fix only what means the same thing (like letter case in an email). Reject anything that needs a guess.
- Rules that need outside information, like the run date, go in a check function, not the model.
- A check that compares two fields skips when either one is missing or empty. The missing one is already reported by its own check.
- Report every problem with its row. No traceback for a user's mistake.
- Catch only errors a user can cause. Let our own bugs crash with a traceback.
- Handle each status on purpose. Never retry a 4xx, except 429. Retry a 500, a 429 and no answer, up to 3 tries in all.
- One email's failure never stops a send. Only a key problem (401, 403) stops it.
- Every send carries an Idempotency-Key, the same on every try, so a retry never sends twice.
- Check the status before reading the body. An error answer may not be JSON.
- Send with a limit on how many at once.
- Send with httpx, not the resend SDK. Why: the SDK reads the address from the environment when it is imported and keeps it in one shared setting, so the guard and the request can use different addresses. It hides the success status code, and it reports "no answer" as code 500, the same as a real crash. Tests also need a fake client set for the whole SDK, where httpx takes one client per call. Anything we want from the SDK, like an Idempotency-Key header, httpx can send too.
- A text's length is what Python's `len()` counts, not what a reader sees. An emoji like 👍🏽 counts as 2.
- Every function has type hints, and pyright must be clean (`uv run pyright`).
- When we learn a new rule in a session, propose it for AGENTS.md. I decide.

## Behaviors first

- I give the expected answers.
- I decide the test cases and their answers. Never change an expected answer to make a test pass.
- You write them as tests: one pytest test per behavior in `test_maillab.py`, named for the behavior it checks, with `assert` lines that call my functions.
- Run the tests with `uv run pytest`.
- You show me the tests failing.
- Then you write the code that makes them pass.
- Expected answers come from me or the data, never from running the code and copying its output. Pick answers that also test the edges.
- Every new test must fail before the code exists. A test that passes straight away proves nothing.
- If a test needs a new piece, stop and ask before writing the code.
- Write no code for a case that has no test yet. Name the case and ask for its expected answer first.

## Testing

- When I ask for a test, check the numbers a second way that does not use Mail-Lab's code (a shell command or another Python module).
- Put any copies outside the project and change no project files.
- When a command crashes on data, check the data before changing the code.
- Read a Python error from the bottom: the last line says what went wrong; the lowest line in our own file says where.
- Green only proves what the tests check. Every rule in `docs/email-rules.md` needs its own tests before we trust an issue.
- When a rule in `docs/email-rules.md` is vague, stop and ask me what it means. Don't guess in the code.
- A test for a limit checks that the limit is reached, not only never passed.
- Don't write tests for what pyright already catches, like passing text where a hint says `date`. Tests check behavior; pyright checks types.

## How I learn

- I have completed up to 15.9 of https://agentfactory.panaversity.org/building-ai-workers/programming-fundamentals/ and I update this number as I learn.
- Write only with what I have learned. If something new would really help, stop and tell me its name in one line. I decide.
- When the code uses something new, show me that piece first and ask me to predict what it does. Stay quiet while I guess. Then run it, and explain a line only when I ask.
