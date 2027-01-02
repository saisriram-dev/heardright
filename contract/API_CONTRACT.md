# HeardRight API contract

Base address on a laptop: `http://localhost:8000`. Online: the Render address in `docs/HANDOVER.md`.
Every shape below is defined in `contract/models.py`. `contract/sample_report.json` is a full example.

| Call | Send | Get back |
|---|---|---|
| `GET /api/health` | nothing | `{ "ok": true, "gemini": true, "sarvam": true, "cache_only": false, "missing_keys": [] }` |
| `GET /api/stats` | nothing | `Stats`. Any number not measured yet is `null` |
| `GET /api/reports` | nothing | list of `{ id, title, language, class_level, before, after, status_before, status_after, page_image_url, is_sample }` |
| `GET /api/reports/{id}` | nothing | `Report` |
| `POST /api/runs` | form: `file` (PDF, PNG or JPG, max 10 MB), `page` (number, PDFs only), `language` (`te`, `hi`, `ta`), `class_level` (8 to 10), `title`, `i_may_use_this` (`true`) | `Run` |
| `GET /api/runs/{id}` | nothing | `Run`. Ask every 1.5 seconds until `state` is `done` or `failed` |
| `POST /api/reports/{id}/retest` | `RetestRequest`. With `keep: true` also the header `X-Admin-Key` | `RetestResult` |
| `POST /api/reports/{id}/approve` | `{ "block_id": "b2" }` and the header `X-Admin-Key` | updated `Report` |
| `GET /api/reports/{id}/lesson.html` | nothing | the fixed lesson as one offline web page |
| `GET /listen/{code}` | nothing | plain page for the human listening test (not JSON) |
| `GET /api/listening/{report_id}` | nothing | `HumanResult` or `null` |

Errors always look like this, in plain words: `{ "error": "This PDF has no page 200. It has 104 pages." }`

## Admin key and limits
- Approve, and retest with `keep: true`, need the admin key in a header called `X-Admin-Key`. Wrong, missing or empty: status 403 and the usual `error` in plain words.
- Retest with `keep: false` is open to everybody and needs no key.
- Each visitor can do 20 retests an hour. After that: status 429 and the usual `error`.

## Words on screen
| Field | Say this |
|---|---|
| `status_before: fail` | Lesson failed |
| `status_after: pass` | Lesson passed |
| `dropped_because: guessable` | Dropped: you can guess it without the lesson |
| `dropped_because: unclear` | Dropped: even a sighted reader can't answer it from this page |
| `dropped_because: repeat` | Dropped: another question already asks this |
| `dropped_because: drawing` | Dropped: it asks how a line is drawn, not what it means |
| `choices: 4` | The lesson doesn't say |
| `state: proposed` | Waiting for a teacher |

## Notes for the frontend
- `box` is `[x0, y0, x1, y1]`, each from 0 to 1. Multiply by the picture's width and height.
- `Report.exam[].before.choices` has three votes. `passed` is already worked out. Do not recalculate scores.
- Every lesson string has an `en` twin. Show the lesson's language big and English small. Put `lang={report.language}` on it.
- A `page_image_url` or `audio_url` that starts with `/` belongs to the backend address, so add it in front. The only exception is `/mock/`, which is the sample data in `frontend/public/mock/`.
- `audio_url` can be `null`. Then show the words and say "No audio for this one".
- `same_page_in` links a report to the same page in another language, like `{ "hi": "clix-hare-tortoise-hi" }`. It can be empty.
- The free Render server sleeps. The first call can take about a minute, so show "Waking the server up".
