# HeardRight: rules for Claude Code

HeardRight gives a lesson an exam before a student has to sit one.
The name asks the only question that matters: did she hear it right?
Learner: blind students in Classes 8 to 10 who study in an Indian language. Barrier: figures that a screen reader skips.
Languages: Telugu is the main demo. Hindi proves it isn't Telugu-only. Tamil is set up but not tested.
Hackathon: GHCI 27, Problem Statement 2, Accessible Learning. Submission day: Sunday 3 January 2027.

## The six AI jobs (use these names everywhere)
- Reader: turns a page image into blocks (text, figures, tables) in reading order. Sees the page.
- Examiner: writes questions from the full page. Sees the page.
- Sighted checker: answers the exam with the full page. If it gets a question wrong, the question is "unclear" and dropped.
- Guesser: answers the exam with NO lesson at all. If it gets a question right, the question is "guessable" and dropped.
- Listener: answers the exam using ONLY the words a screen reader would say. Never gets the image, the answer key or the kept/dropped list.
- Describer: writes what a figure says, in the lesson's language. Never sees the exam questions or answers.

## Rules that must never break
1. The Listener never receives an image, a figure box, or the English translation. There is a test for this. Never delete it.
2. The Describer never receives questions, options or answers. There is a test for this too.
3. Never invent a score, a user count or a quote. If a number was not measured, return null and let the screen say "Not measured yet".
4. Field names come from contract/models.py. Do not rename them. If one must change, stop and ask me.
5. Sample data has is_sample = true and the screen must show a "Sample data" banner for it.
6. Never print, commit or log an API key. Keys live in backend/.env only. Never edit or open .env; tell me what to add.
7. A person approves every description before it counts as final. AI output starts as "proposed".
8. No language is written straight into the code. Everything about a language lives in backend/app/ai/languages.py. Only say a language is "tested" when real scores for it exist in backend/eval/results/.
9. Sarvam credit is limited (about 300). Use saved answers first, and never run an eval twice without asking.

## Who owns which folder
- Sri Ram (backend): backend/, demo-course/, docs/, .github/
- Adithya (frontend): frontend/
- Ashwin (customer discovery): discovery/
- contract/ : frozen after the handover. Change it only if Sri Ram and Adithya both agree.
- frontend_reference/ : read only. Copy from it, never edit it.
Only edit files in the folders of the person you are working for. If you don't know who that is, ask first.

## How to work
- Small steps. After each step run the checks yourself and show me the output.
- If something fails twice the same way, stop, explain it in plain words and give me two options.
- Use simple words with me. Say what changed and what I should see on my screen.
- Do not add features that the prompt did not ask for.
- Read the official docs page before you use an API you have not used in this repo yet. Model names change.
- Windows machine. Give PowerShell commands.
- Never run: git push --force, git reset --hard, git clean, or anything that deletes a folder.
- When I say "commit", run git status, show me the file list, check that no .env file is in it, then commit with the message I gave.
