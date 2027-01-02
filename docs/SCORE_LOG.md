# Score log

Real measured results only. Add new lines at the bottom. Never change or delete an old line.

| Date | Book | PDF page | Eyes | Questions kept | Before | After | Description rules |
|---|---|---|---|---|---|---|---|
| 2 January 2027 | Telugu | 83 | claude-opus-5-6 | 10 of 12 | 10 | 50 | First rules (under 90 words) |
| 2 January 2027 | Telugu | 83 | claude-opus-5-6 | 10 of 12 | 10 | 60 | New rules (every label, how long, how steep, limit 120 words) |

Both rows in the table above used thinking level "low".

2 January 2027, 15:54: Thinking level for Listener and Guesser changed from low to medium. Decided before any medium score was seen, but after seeing page 83 at low. It stays medium for all later scores.

New page chosen before any score was seen: Telugu PDF page 87. We will report it whatever it gets, with no changes to the rules.

| Date | Book | PDF page | Eyes | Questions kept | Before | After | Description rules | Thinking level |
|---|---|---|---|---|---|---|---|---|
| 2 January 2027 | Telugu | 83 | claude-opus-5-6 | 11 of 12 | 9 | 36 | New rules (every label, how long, how steep, limit 120 words) | medium |
| 2 January 2027 | Telugu | 87 | claude-opus-5-6 | 7 of 12 | 0 | 14 | New rules (every label, how long, how steep, limit 120 words) | medium |

All Sarvam calls so far wrote about 65 tokens each, so the model was probably not thinking at low or medium. Being checked.

Found: response_format turned the Listener's and Guesser's thinking off. All scores above were made without thinking. Fixed for both, before and after. The Listener may now also work out answers from the lesson's words. Decided on a made-up bus timetable, after seeing the scores of pages 83 and 87 above. The descriptions were not changed.

## With thinking

| Date | Book | PDF page | Eyes | Questions kept | Before | After | Description rules | Thinking level |
|---|---|---|---|---|---|---|---|---|
| 2 January 2027 | Telugu | 83 | claude-opus-5-6 | 9 of 12 | 0 | 100 | New rules (every label, how long, how steep, limit 120 words) | medium |
| 2 January 2027 | Telugu | 87 | claude-opus-5-6 | 7 of 12 | 14 | 100 | New rules (every label, how long, how steep, limit 120 words) | medium |
| 2 January 2027 | Hindi | 157 | claude-opus-5-6 | 7 of 12 | 29 | 100 | New rules (every label, how long, how steep, limit 120 words) | medium |
| 2 January 2027 | Hindi | 161 | claude-opus-5-6 | 10 of 19 | 20 | 100 | New rules (every label, how long, how steep, limit 120 words) | medium |

The Listener was fixed after seeing both pages, so new pages are still needed as proof.

Chosen before any score was seen: Telugu 81, 82, 83, 85, 86, 87, 88, 89, 90, 91 and Hindi 157, 159, 161. We report all of them, with no rule changes. 83, 87, 157 and 161 were already scored.

Sri Ram listened to the Telugu and found it old-fashioned and hard to understand. The Describer now uses everyday spoken words. Changed before any new proof page was scored. All 4 reports are made again, and both old and new scores stay in this log.

Hindi 157 failed several times because the description had 121 to 131 words. Answers of up to 130 words are now accepted. The prompt did not change, and no finished page was scored again.

## Step 9: all chosen pages, with everyday words

Eyes: claude-opus-5-6. Listener: sarvam-105b. Thinking level: medium. Finished on 2 January 2027.

| Book | PDF page | Questions kept | Before | After |
|---|---|---|---|---|
| Telugu | 81 | not scored | not scored | not scored |
| Telugu | 82 | 6 of 12 | 33 | 83 |
| Telugu | 83 | 9 of 12 | 0 | 100 |
| Telugu | 85 | 10 of 12 | 10 | 90 |
| Telugu | 86 | 8 of 12 | 25 | 88 |
| Telugu | 87 | 7 of 12 | 14 | 100 |
| Telugu | 88 | 7 of 12 | 14 | 100 |
| Telugu | 89 | not scored | not scored | not scored |
| Telugu | 90 | 6 of 12 | 0 | 50 |
| Telugu | 91 | 5 of 12 | 0 | 80 |
| Hindi | 157 | 7 of 12 | 29 | 100 |
| Hindi | 159 | 9 of 12 | 11 | 100 |
| Hindi | 161 | 10 of 19 | 20 | 100 |

- Telugu 81 was not scored: a printed question lies on top of figure b10, so the Describer cannot see the figure without seeing the question.
- Telugu 89 was not scored: the exam was too weak. It kept 3 questions that need the figure, and at least 4 are needed.
- Telugu 90 failed: 50 after, and a lesson needs 80.
- Average of the 8 scored Telugu pages: 12 before, 86 after. Average of the 3 Hindi pages: 20 before, 100 after. Pages that were not scored are not in an average.
- The Listener was fixed after seeing Telugu 83 and 87, so these two are not new proof.

## Step 9: the same page five times

Telugu 83 from nothing each time, with a new exam and new descriptions.

| Run | Questions kept | Before | After |
|---|---|---|---|
| 1 | 8 of 12 | 12 | 100 |
| 2 | 8 of 12 | 0 | 100 |
| 3 | 8 of 12 | 0 | 100 |
| 4 | 5 of 12 | 0 | 100 |
| 5 | 9 of 12 | 11 | 100 |

Before: lowest 0, highest 12. After: 100 in all five runs.

## Step 9: planted mistakes

30 wrong descriptions, 3 for each of 10 figures. They were written from the descriptions only and committed before the test (ece1f95).

| Mistake | Code: is there a description? | Sarvam: is it good? | HeardRight exam |
|---|---|---|---|
| number | 0 of 10 | 9 of 10 | 7 of 10 |
| swap | 0 of 10 | 9 of 10 | 3 of 10 |
| direction | 0 of 10 | 10 of 10 | 3 of 10 |
| All | 0 of 30 | 28 of 30 | 13 of 30 |

- The HeardRight exam missed 17 of 30. It caught fewer than simply asking Sarvam.
- We did not ask Sarvam about the right descriptions. So we do not know how often it also says no to a good one, and 28 of 30 may look better than it is.
- 6 of the 17 misses are on blank graph paper (Telugu 87 and 88). No kept question is about those two figures, so the exam could not notice them.
- Every mistake and its result: backend/eval/results/planted_table.md.

## The website's "Plant a mistake" button

The first three presses, made by the website's own code and tried once each. The Listener gets only the questions about that figure.

| Report | Figure | Press | What was changed | Result | Score |
|---|---|---|---|---|---|
| clix-hare-tortoise | b1 | 1 | 60 became 90 | caught: q1, q7 | 78 |
| clix-hare-tortoise | b1 | 2 | C and D swapped | caught: q6, q7 | 78 |
| clix-hare-tortoise | b1 | 3 | 7 became 11 | missed | 100 |
| clix-motorcycle | b3 | 1 | 10 became 15 | missed | 100 |
| clix-motorcycle | b3 | 2 | 25 became 38 | caught: q9 | 86 |
| clix-motorcycle | b3 | 3 | 40 became 60 | missed | 100 |

## Fair check for the Sarvam comparison

Decided after seeing the planted mistakes result. Sarvam got the same question about the 10 right descriptions, once each.

| Sarvam: is it good? | Said no |
|---|---|
| 30 wrong descriptions | 28 |
| 10 right descriptions | 9 |

- Sarvam says no to almost everything, so its 28 of 30 does not show that it notices mistakes. The only right description it accepted is Telugu 91, and there it noticed 1 of the 3 mistakes.
- This does not make the exam better: it still caught 13 of 30.
- The exam was not tested in the same way. "Caught" means that a question which passed with the right description now fails, so the right descriptions cannot count as caught. How often a second run alone would break a question was not measured.
- Every answer: backend/eval/results/fair_check.json.
