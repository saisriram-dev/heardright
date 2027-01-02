# Handover: Sri Ram to Adithya

Written on 2 January 2027, after the first deploy. Updated the same evening, after Step 9. "Not ready yet" means exactly that.

- Backend address: https://heardright-api.onrender.com (on a laptop: `http://localhost:8000`)
- Check it opens: [address]/api/health shows "ok": true: yes, checked on 2 January 2027: https://heardright-api.onrender.com/api/health
- Ready demo reports (ids). All four are final: their exams, descriptions and scores will not be made again. They are online after the last push is deployed:
  - `clix-hare-tortoise` (Telugu, PDF page 83)
  - `clix-hare-tortoise-hi` (Hindi, PDF page 157)
  - `clix-motorcycle` (Telugu, PDF page 87)
  - `clix-motorcycle-hi` (Hindi, PDF page 161)
- Demo report to build against first: `sample-hare-tortoise`. It is hand-made sample data (`is_sample: true`), so show the "Sample data" banner. Its scores are made up.
- Last commit message when this was tested online: "Step 8 part 1 deploy settings and admin key."

## Things that do not work yet
- Approvals: Sri Ram has approved the descriptions of the two Telugu reports. The Hindi ones still say `proposed`, until a person approves them.
- `GET /api/stats`: has real numbers for the pages and the planted mistakes. `human` is still `null`. Show "Not measured yet" for it.
- `same_page_in`: filled for all four reports, in both directions.
- The listening test (`/listen/green`, `/listen/blue`): Telugu and Hindi both have two real lessons with audio now.
- Uploads are **off**. `POST /api/runs` answers 503 with a plain sentence. Show that sentence and do not offer the upload as working.
- "Plant a mistake" online: the answers for presses 1, 2 and 3 are saved for figure `b1` of `clix-hare-tortoise` and figure `b3` of `clix-motorcycle`. The exam caught 3 of these 6 and missed 3: press 3 on `clix-hare-tortoise`, presses 1 and 3 on `clix-motorcycle`. The first press for the demo is best on `clix-hare-tortoise`. If `plant.ts` or a description changes, the saved answers no longer fit.
- Retest online: no AI is called for now (`CACHE_ONLY=1`). A description without a saved answer gets 503 and "Only saved AI answers are switched on right now". Show that sentence.
- Approvals and edits of demo reports on the live site are lost when the free server sleeps or restarts. To keep them, approve on the laptop and commit.

## Things that look broken but are fine
- The first call after 15 quiet minutes takes about a minute. Show "Waking the server up".
- `missing_keys` lists `GEMINI_API_KEY` and `SARVAM_API_KEY` online, and `gemini` and `sarvam` are `false`. That is on purpose. Ready reports open without them.
- While there is no real demo report, the list shows only the sample. Later the sample leaves the list, but its own address still works.
- The picture address of the sample starts with `/mock/`. The website serves that one, not the backend.

## Contract changes since the kit
1. `GET /api/health` has a new field `missing_keys`: a list of names, never values. Online it can also name `DATABASE_URL`.
2. `dropped_because` has two new values: `repeat` ("Dropped: another question already asks this") and `drawing` ("Dropped: it asks how a line is drawn, not what it means"). Only `guessable` and `unclear` have a count in `scores`. Count the other two from `exam`.
3. Approve, and retest with `keep: true`, need the admin key in the header `X-Admin-Key`. Wrong, missing or empty: 403 with a plain sentence. Let the teacher type the key. **Never write it into the website's code**, because everybody can read that.
4. Retest with `keep: false` is open to everybody, 20 an hour for each visitor. After that: 429 with a plain sentence.

Not a contract change, but good to know:
- After an edit is kept (`state: "edited"`), `description.en` is empty, because nobody translated the new words. Hide the English line when it is empty.
- After an edit with new words, `heard_after.audio_url` is `null`, because the old sound says the old words. Show the words and "No audio for this one".
- New audio is MP3 (`/audio/<name>.mp3`). Use `audio_url` as it is and do not build the name yourself.
- The sample report can never be changed: approve, and retest with `keep: true`, answer 400 even with the right key.

## Handover call: 20 minutes, screen shared
1. Open the demo report JSON in the browser together.
2. Adithya pulls in GitHub Desktop and sees the new files in backend/.
3. Adithya makes one tiny commit in practice/ and pushes it while you watch.
4. Agree: Adithya edits only frontend/. Sri Ram edits only backend/, demo-course/, docs/ and .github/. Ashwin edits only discovery/.
