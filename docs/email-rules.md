# Rules for every newsletter issue

An issue file must:

1. Start with a line `Subject: ...` of 50 characters or fewer (as counted by Python's `len()`; an emoji like 👍🏽 counts as 2).
2. Then a line `Preview: ...` of 90 characters or fewer (counted the same way). The preview must not repeat the subject: it can't be the same text as the subject, ignoring letter case.
3. Greet the reader: the first line after the Preview (skipping blank lines) starts with `Hi {{first_name}}`.
4. Have exactly one main link, written as `[Button text](https://...)`, between the greeting and the footer. Links in the footer don't count toward this, but every link, the footer's too, must use https. The footer only counts when both of its lines are right; otherwise its links count like any other. A link anywhere else, like above the greeting, counts. One smaller second link is allowed if it uses the same URL as the main link. Two different URLs, or three or more links, are too many.
5. End with a sign-off, then this two-line footer as plain text:
   - a line that starts `You're getting this because`
   - a line that contains `Unsubscribe: {{unsubscribe_url}}`
6. Not use these words in the subject, the preview or the body, in any letter case: `guaranteed`, `risk-free`, `100%`. Each word is one problem, however often it's used. The footer isn't checked.
