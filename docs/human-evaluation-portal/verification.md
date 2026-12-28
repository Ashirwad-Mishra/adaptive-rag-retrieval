# Validation checks

PINs are salted and hashed. SQLite prevents an account from validating the same item version twice. Validation history and earlier records stay in place. The form accepts exactly six-digit PINs. Returning reviewers with a six-digit PIN can use it to resume their earlier progress.

Run the offline tests and local concurrency check from `rag-service`:

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.\.venv\Scripts\python.exe -B -m tests.survey_load
```

The concurrency check submits duplicate HTTP requests from 100 test accounts and verifies that SQLite stores exactly one response per account. It uses a disposable database and measures localhost traffic.
