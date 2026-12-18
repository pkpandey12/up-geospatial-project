"""CEDA HTTP extractor (worked example): src/up_siting/extract/ceda.py.

No test touches the network: a fake transport plays the CEDA API.
"""

import json
import urllib.request
from datetime import date
from pathlib import Path

import pytest

from up_siting.extract.ceda import (
    SOURCE,
    CedaClient,
    CedaError,
    fetch,
    fetch_state,
    load_api_key,
    load_prices,
    load_state_prices,
    month_windows,
)
from up_siting.extract.manifest import read_manifest

DOCS = """\
| source_id | Name | Licence (and where stated) | Status |
|---|---|---|---|
| `agmarknet_ceda` | Mandi prices | CC BY-ND 4.0, non-commercial | API |
"""

GEOGRAPHIES = {
    "output": {
        "type": "success",
        "message": "Data exists",
        "data": [
            {"census_state_id": 1, "census_district_id": 1, "census_district_name": "Kupwara"},
            {
                "census_state_id": 9,
                "census_district_id": 142,
                "census_district_name": "Bulandshahr",
            },
            {"census_state_id": 9, "census_district_id": 132, "census_district_name": "Saharanpur"},
        ],
    }
}
COMMODITIES = {
    "output": {"type": "success", "data": [{"commodity_id": 4, "commodity_name": "Maize"}]}
}
EMPTY = {"output": {"type": "failure", "message": "No data", "data": []}}


def _price_row(day: str, district: int, market: int, modal: float) -> dict:
    return {
        "date": f"{day}T00:00:00.000Z",
        "commodity_id": 4,
        "census_state_id": 9,
        "census_district_id": district,
        "market_id": market,
        "min_price": modal - 20,
        "max_price": modal + 20,
        "modal_price": modal,
    }


class FakeApi:
    """Answers like the CEDA API; `prices` maps 'YYYY-MM' to rows (missing month = no data)."""

    def __init__(self, prices: dict[str, list[dict]], fail: dict[str, list[int]] | None = None):
        self.prices = prices
        self.fail = fail or {}  # 'YYYY-MM' -> statuses to return before succeeding
        self.calls: list[tuple[str, dict | None]] = []
        self.ok_headers: dict[str, str] = {}  # headers sent with every 200

    def __call__(
        self, req: urllib.request.Request, timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        assert req.get_header("Authorization") == "Bearer test-key"
        path = req.full_url.removeprefix("https://api.ceda.ashoka.edu.in/v1")
        body = json.loads(req.data) if req.data else None
        self.calls.append((path, body))
        if path == "/agmarknet/geographies":
            return 200, self.ok_headers, json.dumps(GEOGRAPHIES).encode()
        if path == "/agmarknet/commodities":
            return 200, self.ok_headers, json.dumps(COMMODITIES).encode()
        assert path == "/agmarknet/prices"
        month = body["from_date"][:7]
        if self.fail.get(month):
            status = self.fail[month].pop(0)
            headers = {"Retry-After": "300"} if status == 429 else {}
            return status, headers, b'{"message": "busy"}'
        rows = self.prices.get(month)
        out = {"output": {"type": "success", "data": rows}} if rows else EMPTY
        return 200, self.ok_headers, json.dumps(out).encode()


def _client(api: FakeApi, **kwargs) -> CedaClient:  # type: ignore[no-untyped-def]
    return CedaClient(api_key="test-key", transport=api, sleep=lambda _s: None, **kwargs)


@pytest.fixture
def repo(tmp_path: Path) -> dict[str, Path]:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "data-sources.md").write_text(DOCS, encoding="utf-8")
    (tmp_path / "data" / "raw").mkdir(parents=True)
    return {
        "root": tmp_path,
        "raw": tmp_path / "data" / "raw",
        "docs": tmp_path / "docs" / "data-sources.md",
    }


def _fetch(api: FakeApi, repo: dict[str, Path], today: str, first="2024-01", last="2024-02"):  # type: ignore[no-untyped-def]
    return fetch(
        _client(api),
        ["maize"],
        first,
        last,
        raw_dir=repo["raw"],
        data_sources_md=repo["docs"],
        repo_root=repo["root"],
        today=today,
        log=lambda _m: None,
    )


# ---------------------------------------------------------------- months
def test_month_windows_cover_whole_months_including_leap_february() -> None:
    windows = month_windows("2023-12", "2024-02")
    assert windows == [
        ("2023-12", date(2023, 12, 1), date(2023, 12, 31)),
        ("2024-01", date(2024, 1, 1), date(2024, 1, 31)),
        ("2024-02", date(2024, 2, 1), date(2024, 2, 29)),
    ]
    with pytest.raises(ValueError, match="after"):
        month_windows("2024-03", "2024-02")


# ---------------------------------------------------------------- key
def test_api_key_comes_from_env_then_dotenv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("POSTGRES_USER=x\nCEDA_API_KEY='from-file'\n", encoding="utf-8")
    monkeypatch.delenv("CEDA_API_KEY", raising=False)
    assert load_api_key(env_file) == "from-file"
    monkeypatch.setenv("CEDA_API_KEY", "from-env")
    assert load_api_key(env_file) == "from-env"
    monkeypatch.delenv("CEDA_API_KEY")
    with pytest.raises(CedaError, match="not set"):
        load_api_key(tmp_path / "missing.env")


# ---------------------------------------------------------------- retries
def _waiting_client(api: FakeApi, waits: list[float], **kwargs) -> CedaClient:  # type: ignore[no-untyped-def]
    return CedaClient(
        api_key="test-key",
        transport=api,
        sleep=waits.append,
        pause_seconds=0,
        log=lambda _m: None,
        **kwargs,
    )


def test_retries_busy_server_with_backoff() -> None:
    api = FakeApi(
        {"2024-01": [_price_row("2024-01-02", 142, 1, 2200)]}, fail={"2024-01": [502, 504]}
    )
    waits: list[float] = []
    payload = _waiting_client(api, waits).prices(4, [142], date(2024, 1, 1), date(2024, 1, 31))
    assert json.loads(payload)["output"]["data"][0]["modal_price"] == 2200
    assert waits[:2] == [2.0, 4.0]  # exponential backoff


def test_rate_limit_waits_for_retry_after_then_succeeds() -> None:
    api = FakeApi({"2024-01": [_price_row("2024-01-02", 142, 1, 2200)]}, fail={"2024-01": [429]})
    waits: list[float] = []
    _waiting_client(api, waits).prices(4, [142], date(2024, 1, 1), date(2024, 1, 31))
    assert waits[0] == 305.0  # Retry-After (300 s) + 5 s margin


def test_spent_quota_waits_for_the_window_to_reset() -> None:
    api = FakeApi({"2024-01": [_price_row("2024-01-02", 142, 1, 2200)]})
    api.ok_headers = {"ratelimit-remaining": "0", "ratelimit-reset": "1200"}  # any case
    waits: list[float] = []
    _waiting_client(api, waits).prices(4, [142], date(2024, 1, 1), date(2024, 1, 31))
    assert waits == [1205.0]


def test_gives_up_after_max_attempts() -> None:
    api = FakeApi({}, fail={"2024-01": [504] * 10})
    with pytest.raises(CedaError, match="gave up after 3 attempts"):
        _client(api, max_attempts=3).prices(4, [142], date(2024, 1, 1), date(2024, 1, 31))


def test_gives_up_when_still_rate_limited() -> None:
    api = FakeApi({}, fail={"2024-01": [429] * 10})
    with pytest.raises(CedaError, match="still rate-limited after 2 waits"):
        _client(api, max_rate_waits=2, log=lambda _m: None).prices(
            4, [142], date(2024, 1, 1), date(2024, 1, 31)
        )


def test_bad_key_fails_fast_without_echoing_it() -> None:
    def refuse(_req: urllib.request.Request, _timeout: float) -> tuple[int, dict, bytes]:
        return 401, {}, b'{"message": "Unauthorised"}'

    client = CedaClient(api_key="secret-key-123", transport=refuse, sleep=lambda _s: None)
    with pytest.raises(CedaError) as info:
        client.request("GET", "/agmarknet/commodities")
    assert "401" in str(info.value)
    assert "secret-key-123" not in str(info.value)


# ---------------------------------------------------------------- fetch → raw → manifest
def test_fetch_saves_registers_and_resumes(repo: dict[str, Path]) -> None:
    jan = [_price_row("2024-01-02", 142, 1, 2200), _price_row("2024-01-02", 132, 7, 2150)]
    api = FakeApi({"2024-01": jan})  # February has no data

    report = _fetch(api, repo, today="2024-03-01")
    assert (report.fetched, report.empty, report.rows, report.failed) == (2, 1, 2, [])
    # Only UP's district ids are requested.
    price_calls = [body for path, body in api.calls if path == "/agmarknet/prices"]
    assert price_calls[0]["district_id"] == [132, 142]
    assert price_calls[0]["state_id"] == 9

    records = {Path(r.file).name: r for r in read_manifest(SOURCE, repo["raw"])}
    assert set(records) == {
        "geographies.json.gz",
        "commodities.json.gz",
        "prices_maize_2024-01.json.gz",
        "prices_maize_2024-02.json.gz",
    }
    jan_rec = records["prices_maize_2024-01.json.gz"]
    assert jan_rec.fetched_by == "extractor"
    assert jan_rec.licence == "CC BY-ND 4.0, non-commercial"
    assert "rows=2" in (jan_rec.notes or "")
    assert jan_rec.file.startswith("data/raw/agmarknet_ceda/ingest_date=2024-03-01/")

    # Same day again: nothing new to ask for, no duplicate manifest lines.
    api.calls.clear()
    again = _fetch(api, repo, today="2024-03-01")
    assert (again.fetched, again.skipped) == (0, 2)
    assert len(read_manifest(SOURCE, repo["raw"])) == 4

    # A later day: only the empty month is asked for again (its data may have arrived).
    api.prices["2024-02"] = [_price_row("2024-02-05", 142, 1, 2300)]
    later = _fetch(api, repo, today="2024-04-01")
    assert (later.fetched, later.skipped, later.rows) == (1, 1, 1)


def test_a_failing_month_is_reported_and_the_rest_continue(repo: dict[str, Path]) -> None:
    api = FakeApi(
        {"2024-02": [_price_row("2024-02-05", 142, 1, 2300)]},
        fail={"2024-01": [400]},  # a client error is not retried
    )
    report = _fetch(api, repo, today="2024-03-01")
    assert report.failed == ["maize 2024-01"]
    assert report.fetched == 1


# ---------------------------------------------------------------- tidy table
def test_load_prices_uses_newest_ingest_and_names_districts(repo: dict[str, Path]) -> None:
    api = FakeApi({"2024-01": [_price_row("2024-01-02", 142, 1, 2200)]})
    _fetch(api, repo, today="2024-03-01")
    api.prices["2024-02"] = [_price_row("2024-02-05", 132, 7, 2300)]
    _fetch(api, repo, today="2024-04-01")

    prices = load_prices(repo["raw"], repo["root"])
    assert len(prices) == 2
    assert list(prices["district_name"]) == ["Bulandshahr", "Saharanpur"]
    assert list(prices["date"]) == [date(2024, 1, 2), date(2024, 2, 5)]
    assert set(prices["commodity"]) == {"maize"}
    assert list(prices["ingest_date"]) == ["2024-03-01", "2024-04-01"]


# ---------------------------------------------------------------- state level
def test_fetch_state_is_one_call_per_commodity_without_districts(repo: dict[str, Path]) -> None:
    api = FakeApi({"2024-01": [{**_price_row("2024-01-02", 0, 0, 2200)}]})
    report = fetch_state(
        _client(api),
        ["maize"],
        "2024-01",
        "2024-03",
        raw_dir=repo["raw"],
        data_sources_md=repo["docs"],
        repo_root=repo["root"],
        today="2024-04-01",
        log=lambda _m: None,
    )
    assert (report.fetched, report.rows) == (1, 1)
    (path, body), *_ = api.calls
    assert path == "/agmarknet/prices"
    assert "district_id" not in body  # no districts = the state average
    assert (body["from_date"], body["to_date"]) == ("2024-01-01", "2024-03-31")

    state = load_state_prices(repo["raw"], repo["root"])
    assert list(state["modal_price"]) == [2200]
    assert list(state["date"]) == [date(2024, 1, 2)]
