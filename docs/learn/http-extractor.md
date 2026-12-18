# The HTTP extractor pattern (`uv run fetch-ceda`)

**What it is.** A small program that asks a web API for data, in pieces, and saves what the
server sent into `data/raw/` with a manifest record. It doesn't clean or reshape anything:
that's a separate step that reads `raw/`.

**Why here.** CEDA's portal download didn't work and the chart export was state-level only,
but CEDA has an API with daily prices per market. Five crops × 130 months is too many clicks,
and few enough calls for a script. This is the first extractor; Phase 2's Airflow tasks will
call functions like this one rather than reimplement them.

Code: `src/up_siting/extract/ceda.py` (worked example). Tests: `tests/test_extract_ceda.py`.

## Concepts that matter

1. **Chunk the request.** One call for 71 districts × a year timed out at the server (HTTP 504
   after 60 s); one month returns in about a second. Pick the chunk from what the server
   copes with, not from what is convenient.
2. **Save bytes, not objects.** The response is stored exactly as received (gzipped), so
   raw/ proves what the server said. Parsing happens later in `load_prices()`; a parsing bug
   is fixed by re-running the parser, not by calling the API again.
3. **Retry only what can succeed.** 5xx (server trouble) is retried with exponential backoff
   (2, 4, 8, 16 s). 400 (bad query) and 401 (bad key) fail at once: retrying won't change
   the answer.
4. **Read the rate-limit headers.** CEDA allows 40 calls per hour (`RateLimit-Policy:
   40;w=3600`); it says how many are left (`RateLimit-Remaining`) and when the window
   resets (`RateLimit-Reset`, `Retry-After`). The first version backed off for 30 s in all
   and burned through retries for an hour; now the client waits exactly until the reset.
   Budget the pull in calls before choosing its scope: 36 calls is an hour, 520 is a night.
5. **Resumable and idempotent.** Each (crop, month) is one file; months already in the
   manifest with rows are skipped, so a re-run after a crash only fetches what's missing,
   and a repeated run adds no duplicate lines. `gzip(mtime=0)` keeps the bytes (and sha256)
   identical for an identical response.
6. **Secrets stay out.** The key comes from `CEDA_API_KEY` (environment or `.env`); it's never
   printed, put in an error message, or written to raw/. `.env.example` carries an empty
   placeholder only.
7. **Testable without the network.** The client takes a `transport` function; tests pass a
   fake API, so they're fast, offline and deterministic.
8. **One manifest.** The extractor calls the same `register_file()` as `make register`, with
   `fetched_by="extractor"`: provenance looks the same however a file arrived.

## Commands

```bash
uv run fetch-ceda                       # maize per market, 2022-11..2025-10 (36 calls)
uv run fetch-ceda --level state         # wheat, paddy, rice: UP average (3 calls)
uv run fetch-ceda --from 2015-01        # backfill maize history later
make fetch-ceda                         # both levels
```

```sql
-- DuckDB: the tidy table the command writes
select commodity, count(*), min(date), max(date)
from 'data/interim/agmarknet_ceda/prices_daily.parquet' group by 1;
```

## Common mistakes

- Asking for everything in one call and reading a 504 as "the API is down".
- Retrying a 401 five times (it only gets the key rate-limited).
- Parsing inside the fetch loop, so a parser change means re-downloading.
- Printing the request headers while debugging: they hold the key.

## Interview questions

- Why store the raw response instead of the parsed rows?
- What makes a fetch idempotent, and why does a scheduler (Airflow) need that?
- Which HTTP status codes would you retry, and why not the others?
- How do you test code that calls an external API?
