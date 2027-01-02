# Putting the backend online with Render

Read from Render's docs on 2 January 2027. Push your commit to GitHub first. Render builds what is on GitHub, not what is on the laptop.

## A. Make the admin key (on the laptop)

1. Open PowerShell and run this. It makes a long random key and copies it, without showing it:

   ```powershell
   ([guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")) | Set-Clipboard
   ```

2. Paste it into your password manager. You need it in step 15, and teachers need it to approve. Never put it in a file in this repo or in a chat.

## B. Make the database

3. Open https://dashboard.render.com and sign in with GitHub.
4. Click **+ New**, then **Postgres**.
5. Name: `heardright-db`. Leave Database and User empty.
6. Region: **Singapore** (closest to India). If Free is not offered there, choose another region and use the same one in step 12.
7. Leave the PostgreSQL version as it is.
8. Plan: **Free**. Check that the price shown is $0. Click **Create database**.
9. Wait until it says it is available. Click **Connect** (top right) and copy the **internal** URL. It has a password in it, so paste it only in step 15.

## C. Make the web service

10. Click **+ New**, then **Web Service**. Under Git Provider, choose the repo `heardright`. If it is not in the list, give Render access to it on GitHub.
11. Name: `heardright-api`. Language: **Python 3**. Branch: `main`.
12. Region: **the same as the database**. Otherwise the internal URL does not work.
13. Root Directory: **leave it empty**. Then fill in these two lines exactly:

    | Field | Value |
    |---|---|
    | Build Command | `pip install -r backend/requirements.txt` |
    | Start Command | `cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port $PORT --no-proxy-headers` |

14. Plan: **Free**.
15. Add these environment variables:

    | Name | Value |
    |---|---|
    | `PYTHON_VERSION` | `3.13.5` |
    | `DATABASE_URL` | paste the internal URL from step 9 |
    | `ADMIN_KEY` | paste the key from step 2 |
    | `CACHE_ONLY` | `1` |
    | `UPLOADS_ENABLED` | `0` |
    | `ALLOWED_ORIGINS` | `http://localhost:5173` |
    | `GEMINI_EYES_MODEL` | `gemini-3.8-flash` |
    | `GEMINI_FAST_MODEL` | `gemini-3.5-flash-lite` |
    | `LISTENER_MODEL` | `sarvam-105b` |
    | `TTS_MODEL` | `bulbul:v3` |

    Do **not** add `GEMINI_API_KEY` or `SARVAM_API_KEY` now. The model names are not secret: saved answers are found by them.

    Do **not** add `EYES_PROVIDER=claude_code`. It works only on a laptop, and the server refuses to start with it.
16. Open **Advanced**. Health check path: `/api/health`.
17. Click **Deploy web service**. Wait until it says it is live.
18. In the service, open **Settings**, then **Build**, then **Build Filters**, then **Edit**. Add two included paths: `backend/**` and `contract/**`. Now a change to the website does not restart the backend.
19. Copy the address at the top of the page (it ends in `.onrender.com`), add `/api/health` and open it. You should see `"ok":true`, `"cache_only":true` and `"missing_keys":["GEMINI_API_KEY","SARVAM_API_KEY"]`.
    - `ADMIN_KEY` or `DATABASE_URL` in that list means step 15 went wrong.
    - If the deploy failed, open **Logs** and send the last lines to Claude. Check first that the database URL is not in them.
20. Send the address to Claude for the live test. Do not send the admin key.

Later, when the website has its own address, change `ALLOWED_ORIGINS` to that address, with `https://` and without a `/` at the end. Put a comma between two addresses.

## Limits of the free plans

| | Free web service | Free Postgres |
|---|---|---|
| Size | 512 MB memory, 0.1 CPU (we used about 114 MB on the laptop) | 1 GB, one database for each workspace |
| Sleep | After 15 minutes without visitors. Waking up takes about one minute | Render may restart it at any time |
| Month | 750 hours for the whole workspace. That is enough for one service all month | |
| Saved files | All lost at every sleep, restart and deploy | Kept |
| **End** | | **Expires 30 days after you make it. 14 days later it is deleted** |
| Backups | | None |

- **A database made on 2 January 2027 stops on 1 February 2027.** From then the server cannot start and the reports do not open, until you upgrade the database or make a new one.
- Save the listening answers often: open `/admin/listening.csv?key=...` on the live address and keep the file out of this repo.

## What a restart forgets

- Kept in Postgres: listening answers, the Sarvam spending, uploaded reports (7 days).
- **Lost: approvals and edits of the demo reports made on the live site.** Demo reports are files. To keep an approval, make it on the laptop and commit it.
- The counters of the visitor limits start again from zero.
