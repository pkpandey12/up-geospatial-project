"""Fetch Agmarknet mandi prices for UP from the CEDA API into data/raw/agmarknet_ceda/.

WORKED EXAMPLE: the HTTP extractor pattern. One small, boring loop that every later API
source copies:

    for each (commodity, month):
        skip it if raw/ already holds it          <- resumable: re-run after a crash
        POST the query, retry politely on 429/5xx <- APIs fail; we don't hammer them
        save the response BYTES, gzip, unchanged  <- raw is what the server sent
        register_file(..., fetched_by="extractor") <- same manifest as manual downloads

Then, separately, `load_prices()` flattens the raw files into one tidy table. Fetching and
parsing are kept apart on purpose: if the parsing is wrong we fix it and re-run it over
raw/, without calling the API again.

Why month by month: one call for all 71 districts × a whole year timed out at the server
(HTTP 504 after 60 s); one month for all districts returns in ~1 s.

The rate limit: 40 requests per hour per key (`RateLimit-Policy: 40;w=3600`). The client
waits for the window to reset, so 36 months of one crop takes about an hour, unattended.

API (docs: https://api.ceda.ashoka.edu.in/documentation/):
    POST {API_BASE}/agmarknet/prices
    Authorization: Bearer <CEDA_API_KEY>
    {"commodity_id": 4, "state_id": 9, "district_id": [132, ...],
     "from_date": "2024-01-01", "to_date": "2024-01-31"}
    -> {"output": {"type": "success", "message": "...", "data": [
           {"date": "2024-01-01T00:00:00.000Z", "commodity_id": 4, "census_state_id": 9,
            "census_district_id": 142, "market_id": 2537,
            "min_price": 2150, "max_price": 2300, "modal_price": 2200}, ...]}}
    Prices are ₹/quintal, one row per market per trading day. District ids are Census 2011
    codes (71 UP districts; Amethi, Hapur, Sambhal, Shamli have none, see DQ-003).

The API key: CEDA_API_KEY in the environment, else in the repo's .env (git-ignored). It is
never printed, logged or written to raw/.

Licence: non-commercial, CC BY-ND 4.0, credit "CEDA, Ashoka University" (docs/data-sources.md).

Usage:
    uv run fetch-ceda                       # maize per market, 2022-11..2025-10 (36 calls)
    uv run fetch-ceda --level state         # wheat, paddy, rice state average (3 calls)
    uv run fetch-ceda --from 2015-01        # backfill maize history (skips what's in raw/)

Learn: docs/learn/http-extractor.md
"""

import argparse
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from up_siting.common.paths import DOCS_DIR, INTERIM_DIR, RAW_DIR, REPO_ROOT
from up_siting.extract.manifest import IST, read_manifest, register_file

SOURCE = "agmarknet_ceda"
API_BASE = "https://api.ceda.ashoka.edu.in/v1"
UP_STATE_ID = 9  # Census 2011 state code, as the API's /agmarknet/geographies lists it
USER_AGENT = "up-siting/0.1 (research; non-commercial)"

# Commodity ids from GET /agmarknet/commodities. Broken Rice (293) is left out: the API has
# no UP rows for it at any level, 2015-2025 (DQ-010).
COMMODITIES: dict[str, int] = {"wheat": 1, "paddy_common": 2, "rice": 3, "maize": 4}

RETRY_STATUS = {429, 500, 502, 503, 504}
_PRICE_FILE = re.compile(r"^prices_(?P<commodity>[a-z_]+)_(?P<month>\d{4}-\d{2})\.json\.gz$")
_ROWS_NOTE = re.compile(r"\brows=(\d+)\b")


class CedaError(RuntimeError):
    """The API refused the request (bad key, bad query) or kept failing after retries."""


# ---------------------------------------------------------------- the API key
def load_api_key(env_file: Path = REPO_ROOT / ".env") -> str:
    """CEDA_API_KEY from the environment, else from .env. Raises CedaError if neither has it."""
    key = os.environ.get("CEDA_API_KEY", "").strip()
    if not key and env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.partition("=")
            if sep and name.strip() == "CEDA_API_KEY":
                key = value.strip().strip("'\"")
    if not key:
        raise CedaError(
            "CEDA_API_KEY is not set: add `CEDA_API_KEY=<your key>` to .env (never commit it)"
        )
    return key


# ---------------------------------------------------------------- HTTP with retries
# A transport takes a Request and a timeout and returns (status, headers, body). Tests pass
# a fake one, so no test ever touches the network.
Transport = Callable[[urllib.request.Request, float], tuple[int, dict[str, str], bytes]]


def urllib_transport(
    request: urllib.request.Request, timeout: float
) -> tuple[int, dict[str, str], bytes]:
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:  # 4xx/5xx still carry a status, headers and a body
        return exc.code, dict(exc.headers or {}), exc.read()


def _header_seconds(headers: dict[str, str], *names: str) -> float | None:
    """The first of `names` present in `headers` as a number of seconds (case-insensitive)."""
    lower = {k.lower(): v for k, v in headers.items()}
    for name in names:
        try:
            return float(lower[name.lower()])
        except (KeyError, ValueError):
            continue
    return None


@dataclass
class CedaClient:
    """CEDA API client. The API allows 40 requests per hour per key (header
    `RateLimit-Policy: 40;w=3600`), so the client reads the rate-limit headers and waits for
    the window to reset instead of failing: a full pull runs for hours, unattended.
    """

    api_key: str
    transport: Transport = urllib_transport
    timeout: float = 90.0
    max_attempts: int = 5  # for 5xx and network errors
    backoff_seconds: float = 2.0  # waits 2, 4, 8, 16 s between those attempts
    max_rate_waits: int = 3  # 429s waited out per request before giving up
    max_wait_seconds: float = 3700.0  # longest single wait: just over the 1-hour window
    pause_seconds: float = 0.5  # between successful calls: be a polite client
    sleep: Callable[[float], None] = time.sleep
    log: Callable[[str], None] = print

    def _wait(self, seconds: float, why: str) -> None:
        seconds = min(max(seconds, 0.0), self.max_wait_seconds)
        if seconds >= 60:
            self.log(f"{why}: waiting {seconds / 60:.0f} min")
        self.sleep(seconds)

    def request(self, method: str, path: str, body: dict | None = None) -> bytes:
        """Send one request and return the raw response body (bytes, unparsed)."""
        data = json.dumps(body).encode() if body is not None else None
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        last_problem = ""
        attempt = rate_waits = 0
        while True:
            req = urllib.request.Request(API_BASE + path, data=data, headers=headers, method=method)
            try:
                status, resp_headers, payload = self.transport(req, self.timeout)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                status, resp_headers, payload = 0, {}, b""
                last_problem = f"network error: {exc}"
            if status == 200:
                remaining = _header_seconds(resp_headers, "RateLimit-Remaining")
                reset = _header_seconds(resp_headers, "RateLimit-Reset")
                if remaining == 0 and reset is not None:
                    # Used the hour's quota: wait now rather than collect a 429 next call.
                    self._wait(reset + 5, "rate limit reached (40 requests/hour)")
                else:
                    self.sleep(self.pause_seconds)
                return payload
            if status in (401, 403):
                # Never echo the key; the server's message says enough.
                raise CedaError(f"{path}: HTTP {status}, check CEDA_API_KEY in .env")
            if status == 429:
                rate_waits += 1
                if rate_waits > self.max_rate_waits:
                    raise CedaError(f"{path}: still rate-limited after {self.max_rate_waits} waits")
                wait = _header_seconds(resp_headers, "Retry-After", "RateLimit-Reset")
                self._wait((wait if wait is not None else 60.0) + 5, "HTTP 429 (rate limit)")
                continue
            if status and status not in RETRY_STATUS:
                raise CedaError(f"{path}: HTTP {status}: {payload[:200]!r} for body {body}")
            attempt += 1
            last_problem = last_problem if status == 0 else f"HTTP {status}"
            if attempt >= self.max_attempts:
                raise CedaError(
                    f"{path}: gave up after {self.max_attempts} attempts ({last_problem})"
                )
            self.sleep(self.backoff_seconds * 2 ** (attempt - 1))

    def prices(
        self, commodity_id: int, district_ids: list[int] | None, start: date, end: date
    ) -> bytes:
        """Daily prices per market (district_ids given) or the UP state average (None)."""
        body: dict = {"commodity_id": commodity_id, "state_id": UP_STATE_ID}
        if district_ids is not None:
            body["district_id"] = district_ids
        body |= {"from_date": start.isoformat(), "to_date": end.isoformat()}
        return self.request("POST", "/agmarknet/prices", body)


def parse_output(payload: bytes) -> list[dict]:
    """The `data` rows of a CEDA response ([] when the server says there is none)."""
    body = json.loads(payload)
    output = body.get("output", body)
    if not isinstance(output, dict):
        raise CedaError(f"unexpected response shape: {str(body)[:200]}")
    rows = output.get("data")
    return rows if isinstance(rows, list) else []


def up_districts(geographies_payload: bytes) -> list[dict]:
    """UP's rows from GET /agmarknet/geographies: census_district_id + census_district_name."""
    return [r for r in parse_output(geographies_payload) if r.get("census_state_id") == UP_STATE_ID]


# ---------------------------------------------------------------- months
def month_windows(first: str, last: str) -> list[tuple[str, date, date]]:
    """('YYYY-MM', first day, last day) for every month from `first` to `last`, inclusive."""
    y, m = (int(p) for p in first.split("-"))
    end_y, end_m = (int(p) for p in last.split("-"))
    if (y, m) > (end_y, end_m):
        raise ValueError(f"--from {first} is after --to {last}")
    out = []
    while (y, m) <= (end_y, end_m):
        nxt_y, nxt_m = (y + 1, 1) if m == 12 else (y, m + 1)
        last_day = date.fromordinal(date(nxt_y, nxt_m, 1).toordinal() - 1)
        out.append((f"{y:04d}-{m:02d}", date(y, m, 1), last_day))
        y, m = nxt_y, nxt_m
    return out


# ---------------------------------------------------------------- raw files
def _save_and_register(
    payload: bytes,
    name: str,
    url: str,
    notes: str,
    today: str,
    raw_dir: Path,
    data_sources_md: Path,
    repo_root: Path,
) -> Path:
    """Gzip the response bytes unchanged into today's ingest folder and register them."""
    folder = raw_dir / SOURCE / f"ingest_date={today}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if not path.exists():  # never overwrite raw: keep the first copy of the day
        # mtime=0 makes the gzip bytes depend only on the content, so the same response
        # gives the same sha256 and re-registering it is a no-op.
        path.write_bytes(gzip.compress(payload, mtime=0))
    register_file(  # idempotent; also catches a file saved by a run that crashed before this
        SOURCE,
        path,
        url,
        fetched_by="extractor",
        notes=notes,
        raw_dir=raw_dir,
        data_sources_md=data_sources_md,
        repo_root=repo_root,
    )
    return path


def _done_months(raw_dir: Path, today: str) -> set[tuple[str, str]]:
    """(commodity, month) pairs that need no new call.

    A month is done if any ingest holds rows for it, or today's ingest already has it (even
    empty). Empty months from earlier days are fetched again: the data may have arrived.
    """
    done = set()
    for rec in read_manifest(SOURCE, raw_dir):
        match = _PRICE_FILE.match(Path(rec.file).name)
        if match and (_rows_in(rec.notes) > 0 or rec.ingest_date == today):
            done.add((match["commodity"], match["month"]))
    return done


def _rows_in(notes: str | None) -> int:
    """The `rows=N` count the extractor writes into a record's notes (0 if absent)."""
    match = _ROWS_NOTE.search(notes or "")
    return int(match.group(1)) if match else 0


@dataclass
class FetchReport:
    fetched: int = 0
    skipped: int = 0
    empty: int = 0
    rows: int = 0
    failed: list[str] = field(default_factory=list)


def fetch(
    client: CedaClient,
    commodities: Iterable[str],
    first: str,
    last: str,
    *,
    raw_dir: Path = RAW_DIR,
    data_sources_md: Path = DOCS_DIR / "data-sources.md",
    repo_root: Path = REPO_ROOT,
    today: str | None = None,
    log: Callable[[str], None] = print,
) -> FetchReport:
    """Fetch every (commodity, month) not yet in raw/; returns counts and the failures.

    A month that keeps failing is logged and left out, so one bad month doesn't stop the
    run; re-running picks it up.
    """
    today = today or datetime.now(IST).date().isoformat()
    report = FetchReport()
    save = {
        "today": today,
        "raw_dir": raw_dir,
        "data_sources_md": data_sources_md,
        "repo_root": repo_root,
    }

    # Lookups first, once per ingest date: the district ids to ask for, and their names.
    geo = client.request("GET", "/agmarknet/geographies")
    districts = up_districts(geo)
    if not districts:
        raise CedaError("geographies lists no Uttar Pradesh districts; has the API changed?")
    district_ids = sorted(int(d["census_district_id"]) for d in districts)
    for name, payload in (
        ("geographies.json.gz", geo),
        ("commodities.json.gz", client.request("GET", "/agmarknet/commodities")),
    ):
        url = f"{API_BASE}/agmarknet/{name.split('.')[0]}"
        _save_and_register(payload, name, url, "lookup", **save)
    log(f"{len(district_ids)} UP districts")

    done = _done_months(raw_dir, today)
    for commodity in commodities:
        commodity_id = COMMODITIES[commodity]
        for month, start, end in month_windows(first, last):
            if (commodity, month) in done:
                report.skipped += 1
                continue
            try:
                payload = client.prices(commodity_id, district_ids, start, end)
                rows = parse_output(payload)
            except (CedaError, json.JSONDecodeError) as exc:
                log(f"FAILED {commodity} {month}: {exc}")
                report.failed.append(f"{commodity} {month}")
                continue
            notes = (
                f"{commodity} (commodity_id {commodity_id}), UP state_id {UP_STATE_ID}, "
                f"{len(district_ids)} districts, {start}..{end}, rows={len(rows)}"
            )
            _save_and_register(
                payload,
                f"prices_{commodity}_{month}.json.gz",
                f"{API_BASE}/agmarknet/prices",
                notes,
                **save,
            )
            report.fetched += 1
            report.rows += len(rows)
            report.empty += 0 if rows else 1
    return report


def fetch_state(
    client: CedaClient,
    commodities: Iterable[str],
    first: str,
    last: str,
    *,
    raw_dir: Path = RAW_DIR,
    data_sources_md: Path = DOCS_DIR / "data-sources.md",
    repo_root: Path = REPO_ROOT,
    today: str | None = None,
    log: Callable[[str], None] = print,
) -> FetchReport:
    """The UP state average, one call per commodity for the whole period.

    For crops whose price is set by the government (wheat, paddy, rice), a statewide series
    is all the cost model needs, and it costs one call instead of one per month.
    """
    today = today or datetime.now(IST).date().isoformat()
    report = FetchReport()
    windows = month_windows(first, last)
    start, end = windows[0][1], windows[-1][2]
    done = {
        Path(rec.file).name
        for rec in read_manifest(SOURCE, raw_dir)
        if rec.ingest_date == today or _rows_in(rec.notes) > 0
    }
    for commodity in commodities:
        name = f"state_prices_{commodity}_{first}_{last}.json.gz"
        if name in done:
            report.skipped += 1
            continue
        commodity_id = COMMODITIES[commodity]
        try:
            payload = client.prices(commodity_id, None, start, end)
            rows = parse_output(payload)
        except (CedaError, json.JSONDecodeError) as exc:
            log(f"FAILED {commodity} state {first}..{last}: {exc}")
            report.failed.append(f"{commodity} state")
            continue
        notes = (
            f"{commodity} (commodity_id {commodity_id}), UP state_id {UP_STATE_ID} state "
            f"average, {start}..{end}, rows={len(rows)}"
        )
        _save_and_register(
            payload,
            name,
            f"{API_BASE}/agmarknet/prices",
            notes,
            today=today,
            raw_dir=raw_dir,
            data_sources_md=data_sources_md,
            repo_root=repo_root,
        )
        report.fetched += 1
        report.rows += len(rows)
        report.empty += 0 if rows else 1
    return report


# ---------------------------------------------------------------- tidy table
def load_prices(raw_dir: Path = RAW_DIR, repo_root: Path = REPO_ROOT) -> pd.DataFrame:
    """One row per (date, commodity, market) from the newest raw file of each month.

    Columns: date, commodity, commodity_id, census_district_id, district_name, market_id,
    min_price, max_price, modal_price (₹/quintal), ingest_date.
    """
    newest: dict[tuple[str, str], tuple[str, Path]] = {}
    geo_file: tuple[str, Path] | None = None
    for rec in read_manifest(SOURCE, raw_dir):
        path = repo_root / rec.file  # manifest paths are relative to the repo root
        name = Path(rec.file).name
        if name == "geographies.json.gz" and (geo_file is None or rec.ingest_date > geo_file[0]):
            geo_file = (rec.ingest_date, path)
        match = _PRICE_FILE.match(name)
        if match:
            key = (match["commodity"], match["month"])
            if key not in newest or rec.ingest_date > newest[key][0]:
                newest[key] = (rec.ingest_date, path)

    frames = []
    for (commodity, _month), (ingest_date, path) in sorted(newest.items()):
        rows = parse_output(gzip.decompress(path.read_bytes()))
        if rows:
            frame = pd.DataFrame(rows)
            frame["commodity"] = commodity
            frame["ingest_date"] = ingest_date
            frames.append(frame)
    columns = [
        "date",
        "commodity",
        "commodity_id",
        "census_district_id",
        "district_name",
        "market_id",
        "min_price",
        "max_price",
        "modal_price",
        "ingest_date",
    ]
    if not frames:
        return pd.DataFrame(columns=columns)
    prices = pd.concat(frames, ignore_index=True)
    prices["date"] = pd.to_datetime(prices["date"], utc=True).dt.tz_localize(None).dt.date
    names = {}
    if geo_file:
        names = {
            int(d["census_district_id"]): d["census_district_name"]
            for d in up_districts(gzip.decompress(geo_file[1].read_bytes()))
        }
    prices["district_name"] = prices["census_district_id"].map(names)
    return prices[columns].sort_values(["commodity", "date", "census_district_id", "market_id"])


_STATE_FILE = re.compile(r"^state_prices_(?P<commodity>[a-z_]+)_\d{4}-\d{2}_\d{4}-\d{2}\.json\.gz$")


def load_state_prices(raw_dir: Path = RAW_DIR, repo_root: Path = REPO_ROOT) -> pd.DataFrame:
    """One row per (date, commodity): the UP state average, ₹/quintal.

    Where state files overlap (different periods or ingest dates), the newest ingest wins.
    Columns: date, commodity, commodity_id, min_price, max_price, modal_price, ingest_date.
    """
    columns = [
        "date",
        "commodity",
        "commodity_id",
        "min_price",
        "max_price",
        "modal_price",
        "ingest_date",
    ]
    frames = []
    for rec in read_manifest(SOURCE, raw_dir):
        match = _STATE_FILE.match(Path(rec.file).name)
        if not match:
            continue
        rows = parse_output(gzip.decompress((repo_root / rec.file).read_bytes()))
        if rows:
            frame = pd.DataFrame(rows)
            frame["commodity"] = match["commodity"]
            frame["ingest_date"] = rec.ingest_date
            frames.append(frame)
    if not frames:
        return pd.DataFrame(columns=columns)
    prices = pd.concat(frames, ignore_index=True)
    prices["date"] = pd.to_datetime(prices["date"], utc=True).dt.tz_localize(None).dt.date
    prices = prices.sort_values("ingest_date").drop_duplicates(["commodity", "date"], keep="last")
    return prices[columns].sort_values(["commodity", "date"]).reset_index(drop=True)


# ---------------------------------------------------------------- CLI
# Default period: the last 3 years with data. CEDA's data ends on 2025-10-30 (DQ-011); move
# DEFAULT_TO forward when CEDA refreshes. Longer history (e.g. --from 2015-01) is a backfill:
# same command, it skips what raw/ already holds.
DEFAULT_FROM, DEFAULT_TO = "2022-11", "2025-10"
# What each level fetches by default (decided 18 Dec 2026): maize varies between districts
# and can rank them; wheat, paddy and rice prices are government-set, so the state average
# is enough.
DEFAULT_COMMODITIES = {"district": ["maize"], "state": ["wheat", "paddy_common", "rice"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch UP mandi prices from the CEDA API.")
    parser.add_argument(
        "--level",
        choices=["district", "state"],
        default="district",
        help="district: daily prices per market, one call per month (default); "
        "state: the UP average, one call per commodity",
    )
    parser.add_argument(
        "--commodity",
        action="append",
        choices=sorted(COMMODITIES),
        help="repeat for several; default: maize (district) or wheat, paddy, rice (state)",
    )
    parser.add_argument("--from", dest="first", default=DEFAULT_FROM, help="YYYY-MM")
    parser.add_argument("--to", dest="last", default=DEFAULT_TO, help="YYYY-MM")
    parser.add_argument(
        "--no-parquet",
        action="store_true",
        help="skip rewriting the tidy tables in data/interim/agmarknet_ceda/",
    )
    args = parser.parse_args(argv)
    commodities = args.commodity or DEFAULT_COMMODITIES[args.level]
    run = fetch if args.level == "district" else fetch_state
    try:
        client = CedaClient(api_key=load_api_key())
        report = run(client, commodities, args.first, args.last)
    except (CedaError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(
        f"fetched {report.fetched} files ({report.empty} empty, {report.rows:,} rows), "
        f"skipped {report.skipped} already in raw/, failed {len(report.failed)}"
    )
    if not args.no_parquet:
        out_dir = INTERIM_DIR / SOURCE
        out_dir.mkdir(parents=True, exist_ok=True)
        for name, table in (
            ("prices_daily.parquet", load_prices()),
            ("state_prices_daily.parquet", load_state_prices()),
        ):
            table.to_parquet(out_dir / name, index=False)
            print(f"wrote {(out_dir / name).relative_to(REPO_ROOT)} ({len(table):,} rows)")
    if report.failed:
        print("failed (re-run to retry): " + ", ".join(report.failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
