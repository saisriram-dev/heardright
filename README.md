# HeardRight

HeardRight gives a lesson an exam before a blind student has to sit one: did they hear it right?

## Run the backend on Windows

You need Python 3.11 or newer (we use 3.13). Open PowerShell in the repo folder:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

If you use [uv](https://docs.astral.sh/uv/), swap the `py` line for `uv venv --seed --python 3.13 .venv`.

Copy `env.example.txt` to `backend/.env` and fill in your keys. Never commit that file.
The app still starts without keys.

Run the tests, then start the server:

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\python -m uvicorn app.main:app --reload
```

Open http://localhost:8000/api/health. `missing_keys` lists any key you still need to add.
