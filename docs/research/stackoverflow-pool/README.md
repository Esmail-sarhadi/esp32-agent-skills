# StackOverflow field-question pool

Raw research input behind the field-failure skills, not a shipped artifact.

- `pool.json`: 96 StackOverflow questions that describe an ESP32 failure in the field, as title text.
- `answers.json`: the top answer for each question that had one, with its score and accepted flag.

The skills in `skills/` cite the thread they came from. These files are kept
so a future skill can be traced back to the question that motivated it, and
so nobody has to scrape the same 96 threads again. Nothing in
`tools/`, `tests/` or the build reads them.

If a question here is not represented by a skill, that is a gap, not a feature.
