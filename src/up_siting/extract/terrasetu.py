"""District groundwater extraction for UP, from TerraSetu's public pages (CGWB data).

TerraSetu republishes CGWB's Dynamic Ground Water Resources assessments as one page per
district: stage of extraction (%), water pumped out, the safe limit and the category, for
every assessment year since 2009. That is the district-level figure INGRES would give,
without its export. Source: Central Ground Water Board; TerraSetu is the mirror.

Same pattern as the CEDA extractor (docs/learn/http-extractor.md): fetch politely, save the
page bytes unchanged into data/raw/terrasetu_gw/, register them, and parse separately.

Politeness: robots.txt allows /groundwater/state/* and /groundwater/district/* (it blocks
/api/, which we never call). One request every 2 s, a descriptive User-Agent.

Usage:
    uv run fetch-terrasetu            # state page + 75 district pages, then the tidy CSV
"""

import argparse
import gzip
import html
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pandas as pd

from up_siting.common.paths import DOCS_DIR, INTERIM_DIR, RAW_DIR, REPO_ROOT
from up_siting.extract.manifest import IST, read_manifest, register_file

SOURCE = "terrasetu_gw"
BASE = "https://www.terrasetu.com"
STATE_PATH = "/groundwater/state/uttar-pradesh"
USER_AGENT = "up-siting/0.1 (research; non-commercial)"

_DISTRICT_LINK = re.compile(r'href="(/groundwater/district/([a-z0-9-]+)-uttar-pradesh)"')
_TITLE = re.compile(r"<title>\s*(.*?)\s*</title>", re.S)
_UNITS = {"thousand m³": 0.001, "million m³": 1.0, "billion m³": 1000.0}  # -> million m³


def fetch_page(url: str, timeout: float = 60.0, attempts: int = 3) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == attempts:
                raise
            print(f"retry {url}: {exc}")
            time.sleep(5 * attempt)
    raise AssertionError("unreachable")


def district_slugs(state_page: bytes) -> list[str]:
    """The district slugs linked from the state page, e.g. 'agra', 'ambedkar-nagar'."""
    return sorted({m.group(2) for m in _DISTRICT_LINK.finditer(state_page.decode("utf-8"))})


def _cells(row: str) -> list[str]:
    raw = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)
    return [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split()) for c in raw]


def _volume_mcm(text: str) -> float | None:
    """'953 million m³' -> 953.0; '46.9 billion m³' -> 46900.0; '–' -> None."""
    match = re.match(r"([\d.,]+)\s+(.*)$", text)
    if not match or match.group(2) not in _UNITS:
        return None
    return float(match.group(1).replace(",", "")) * _UNITS[match.group(2)]


def parse_page(page: bytes) -> pd.DataFrame:
    """The page's assessment table: one row per year.

    Columns: place (from the <title>), year, stage_pct, extraction_mcm, safe_limit_mcm
    (million m³ per year), category.
    """
    text = page.decode("utf-8")
    title = _TITLE.search(text)
    place = html.unescape(title.group(1)).split(" groundwater level")[0] if title else ""
    table = re.search(r"<table.*?</table>", text, re.S)
    if not table:
        raise ValueError(f"no assessment table on the page for {place!r}")
    rows = [_cells(r) for r in re.findall(r"<tr.*?</tr>", table.group(0), re.S)]
    header, body = rows[0], rows[1:]
    expected = ["Year", "Stage", "Pumped out", "Safe limit", "Category"]
    if header[:5] != expected:
        raise ValueError(f"unexpected table header {header} for {place!r}; has the page changed?")
    records = []
    for cells in body:
        stage = re.match(r"([\d.]+)\s*%", cells[1])
        records.append(
            {
                "place": place,
                "year": int(cells[0]),
                "stage_pct": float(stage.group(1)) if stage else None,
                "extraction_mcm": _volume_mcm(cells[2]),
                "safe_limit_mcm": _volume_mcm(cells[3]),
                "category": cells[4] or None,
            }
        )
    return pd.DataFrame(records)


def _save(page: bytes, name: str, url: str, today: str, raw_dir: Path, docs: Path, root: Path):  # type: ignore[no-untyped-def]
    folder = raw_dir / SOURCE / f"ingest_date={today}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if not path.exists():  # raw is never overwritten
        path.write_bytes(gzip.compress(page, mtime=0))
    register_file(
        SOURCE,
        path,
        url,
        fetched_by="extractor",
        notes="TerraSetu groundwater page (CGWB assessments), HTML as served, gzipped",
        raw_dir=raw_dir,
        data_sources_md=docs,
        repo_root=root,
    )


def fetch(
    *,
    raw_dir: Path = RAW_DIR,
    data_sources_md: Path = DOCS_DIR / "data-sources.md",
    repo_root: Path = REPO_ROOT,
    pause_seconds: float = 2.0,
    get: Callable[[str], bytes] = fetch_page,
) -> list[str]:
    """Fetch the state page and every district page not yet saved today; returns failures."""
    today = datetime.now(IST).date().isoformat()
    have = {Path(r.file).name for r in read_manifest(SOURCE, raw_dir) if r.ingest_date == today}
    save = {"today": today, "raw_dir": raw_dir, "docs": data_sources_md, "root": repo_root}
    state = get(BASE + STATE_PATH)
    _save(state, "state_uttar-pradesh.html.gz", BASE + STATE_PATH, **save)
    slugs = district_slugs(state)
    print(f"{len(slugs)} district pages linked from the state page")
    failed = []
    for slug in slugs:
        name = f"district_{slug}.html.gz"
        if name in have:
            continue
        url = f"{BASE}/groundwater/district/{slug}-uttar-pradesh"
        time.sleep(pause_seconds)
        try:
            _save(get(url), name, url, **save)
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"FAILED {slug}: {exc}")
            failed.append(slug)
    return failed


def load(raw_dir: Path = RAW_DIR, repo_root: Path = REPO_ROOT) -> pd.DataFrame:
    """Tidy table from the newest saved page of each district: district_slug × year."""
    newest: dict[str, tuple[str, Path]] = {}
    for rec in read_manifest(SOURCE, raw_dir):
        name = Path(rec.file).name
        if name.startswith("district_") and (
            name not in newest or rec.ingest_date > newest[name][0]
        ):
            newest[name] = (rec.ingest_date, repo_root / rec.file)
    frames = []
    for name, (ingest_date, path) in sorted(newest.items()):
        frame = parse_page(gzip.decompress(path.read_bytes()))
        frame.insert(0, "district_slug", name.removeprefix("district_").removesuffix(".html.gz"))
        frame["ingest_date"] = ingest_date
        frames.append(frame)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch UP district groundwater pages.")
    parser.parse_args(argv)
    failed = fetch()
    table = load()
    out = INTERIM_DIR / SOURCE / "district_extraction.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    print(f"wrote {out.relative_to(REPO_ROOT)} ({len(table)} rows)")
    if failed:
        print("failed (re-run to retry): " + ", ".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
