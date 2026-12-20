# Ask EAIAG

Readers ask a question at `/ask` on the public service (linked as "Ask EAIAG" in the site menu).

- **Free by default.** It searches only stories an editor has approved and published, ranks them
  (BM25 over headline, text, countries and sectors) and shows the best matches with links. No AI cost.
- **Optional short answers** (`EAIAG_ASK_AI=on`). Claude writes two to four sentences using only the
  stories found, which are passed as data. The answer is shown only if it cites at least one of those
  stories and nothing else; otherwise the reader just gets the list. Answers are labelled "Automatic
  answer… not reviewed by an editor". They count against the monthly AI cap like drafting, stop at 90%
  of the cap so drafting keeps priority, and are limited to `EAIAG_ASK_DAILY_LIMIT` (default 40) a day.
  At about US$0.01 each, 40 a day is up to about US$12 a month, so keep it off, or the limit low, until
  EAIAG earns. Turning it on is the owner's decision.
