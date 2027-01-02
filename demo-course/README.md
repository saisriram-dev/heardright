# Demo course

One JSON file for each lesson: the blocks of the page, the descriptions of the figures, and the exam.
The lessons come from our real reports in `backend/data/demo/`. The credit and the licence of each book are in `source`.

Every pull request that changes this folder is checked. A lesson under 80 makes the check red.

To check the lessons yourself, in PowerShell from the repo folder:

```powershell
$env:PYTHONPATH = "backend"
backend\.venv\Scripts\python -m heardright check demo-course/ --min 80
```

If the check says "Run heardright locally first", a lesson changed and its new answers are not saved yet.
Run the command above with `CACHE_ONLY=0` and a Sarvam key in `backend/.env`. That costs Sarvam credit.
Then commit the new files in `backend/data/cache/` together with the lesson.
