# REVIEW.md

What a reviewer checks before a Mail-Lab pull request merges. Every item comes from [AGENTS.md](AGENTS.md).

The `checks` workflow runs `uv run pytest`, `uv run pyright` and `uv run maillab check` on every issue. A green run proves only what those check. So the review has two parts:

1. **What no test can catch.** Read the pull request and the diff for these. Nothing else will find them.
2. **What a test can catch.** Make sure the test exists, is named for the behavior, and would fail without the code.

## Part 1: What no test can catch

### The pull request

- [ ] Every changed file is named in the description, and the description names no file that didn't change. Compare with `gh pr diff <N> --name-only`.
- [ ] Every number in the description is checked against its source, not trusted.
- [ ] The test count in the evidence equals the last merged count, plus the tests the diff adds, minus the tests it removes.
- [ ] A bad merge is undone with a revert pull request, then the test that would have caught it is added. When a pull request adds that test, check that it fails on the change that was reverted.
- [ ] The evidence is the real output of `uv run pytest`, `uv run pyright` and `uv run maillab check`, pasted into the template. Not typed by hand or copied from an older run. It should match the `checks` run on this pull request.
- [ ] The change is on its own branch and arrives as a pull request. Each step was committed and pushed.
- [ ] If AGENTS.md changed, the user decided the new rule.
- [ ] Everything uses uv: adding packages, running code and tests. A new package shows in both `pyproject.toml` and `uv.lock`.

### How the tests were made

- [ ] Expected answers came from the user or the data. None were copied from running the code.
- [ ] No expected answer was changed to make a test pass. Read every changed `assert` line in `test_maillab.py`.
- [ ] Every new test was shown failing before its code existed. A test that passed straight away proves nothing.
- [ ] One pytest test per behavior, in `test_maillab.py`, named for the behavior it checks, with `assert` lines that call our functions.
- [ ] No code for a case that has no test. Every new `if` and `except` path is reached by a test.
- [ ] If a test needed a new piece, the user was asked before its code was written.
- [ ] A test for a limit checks that the limit is reached, not only never passed.
- [ ] No tests for what pyright already catches, like passing text where a hint says `date`.
- [ ] Every rule in `docs/email-rules.md` that the change touches has its own tests. Where a rule was vague, the user said what it means; the code doesn't guess.
- [ ] If the fix is for a crash on data, the data was checked before the code was changed.

### Where code lives

- [ ] One module per job in `src/maillab`: `subscribers`, `dates`, `issue`, `checks`, `outbox`, `mailer`, `commands`.
- [ ] Only `commands` prints. This should find nothing:

  ```bash
  grep -n "print(" src/maillab/*.py | grep -v "commands.py"
  ```

- [ ] Only the command line reads today's date. The logic gets the run date passed in. This should find nothing:

  ```bash
  grep -nE "date\.today|datetime\.now" src/maillab/*.py | grep -v "commands.py"
  ```

- [ ] Command-line code is under `if __name__ == "__main__":`, so importing a file never runs it.
- [ ] A guard sits inside the function that does the risky thing, not only in the command.
- [ ] A rule that needs outside information, like the run date, is in a check function, not the model.

### How data moves

- [ ] Functions pass `Subscriber` and `Issue` objects, never raw rows or raw text.
- [ ] Data from outside goes through the model before any code uses it. A file we wrote is read back through the model too.
- [ ] Rules about meaning, like only @example.com addresses or no future dates, have their own checks. The model only checks shape.
- [ ] Fixes change only what means the same thing, like letter case in an email. Anything that needs a guess is rejected.

### Errors

- [ ] Each `except` catches only an error a user can cause. Our own bugs crash with a traceback. Read every `except` in the diff.

### Sending

- [ ] Sending uses httpx, not the resend SDK. This should find nothing:

  ```bash
  grep -nE "^\s*(import|from) resend" src/maillab/*.py test_maillab.py
  ```

- [ ] The key and the address come from the environment, never from the code.
- [ ] No real person's email address anywhere: code, tests, data, docs. Use `@example.com`, and `@resend.dev` for practice sends. This lists every other address; each hit needs a reason:

  ```bash
  grep -rnoE "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]+" src data docs issues test_maillab.py README.md pyproject.toml | grep -viE "@(example\.com|resend\.dev)$"
  ```

- [ ] An address outside @example.com is allowed only in bad data that a test expects to be rejected, and the test says it's there on purpose.

### Types and learning

- [ ] Every function has type hints. pyright runs in its default mode, which doesn't report a missing hint, so a reviewer has to read for them.
- [ ] The code uses only what the user has learned, up to the number in "How I learn". Anything new was named first, and the user said yes.

## Part 2: What a test can catch

For each rule, find the test. Check that it is named for the behavior and would fail if the code broke the rule.

### Reading and checking

- [ ] Every problem is reported with its row. A user's mistake never shows a traceback.
- [ ] A check that compares two fields skips when either one is missing or empty.
- [ ] Every rule in `docs/email-rules.md` has a test that fails when the rule is broken.
- [ ] A text's length is what `len()` counts. An emoji like 👍🏽 counts as 2.

### Sending

- [ ] Sending works only against localhost. The test calls the sending function directly, so it proves the guard is inside it.
- [ ] Each status is handled on purpose. A 4xx is never retried, except 429. A 500, a 429 and no answer are retried, up to 3 tries in all.
- [ ] One email's failure never stops a send. A 401 or 403 stops it.
- [ ] Every send carries an Idempotency-Key, the same on every try.
- [ ] The status is checked before the body is read. An error answer that isn't JSON is handled.
- [ ] Sends run with a limit on how many at once. The test checks the limit is reached, not only never passed.

### The machine checks

- [ ] The `checks` workflow is green: `uv run pytest`, `uv run pyright`, and `uv run maillab check` on every issue. Main is protected, so nothing merges without it.
