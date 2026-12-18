"""Parse the annexures of Lok Sabha unstarred question 324 (2 Dec 2025): UP sugarcane.

Another instance of the PDF-table pattern (worked example: `extract/lgd.py`; see
docs/learn/pdf-tables.md, "CGWB and Lok Sabha: what differs from LGD").

* **Annexure I**: district-wise sugarcane **yield** (kg/ha), 75 districts, 2012-13 to
  2023-24, source DA&FW. Not production: it can't give cane volume on its own.
* **Annexure II**: mill-wise, district-wise outstanding cane dues (₹ crore), seasons 2024-25
  and 2023-24. Only mills that still owed money are listed (26 and 2), so it is a partial
  mill → district list, not a mill register.

What differs from LGD:

1. The tables are ruled, so `find_tables()` finds every row, but the first page's header
   is split into extra empty columns ("2015-16" is followed by a blank column). Columns are
   therefore located **by header text** (the year labels), not by position.
2. On that page the serial number sits one column left of its "Sl." header, so the serial
   is "the first number left of the District column".
3. Missing values come in two kinds: "-" (printed: not reported) and "" (a blank cell,
   Baghpat 2023-24). Both stay as printed; the loader turns them into nulls and keeps
   which kind it was.
4. Annexure II has two tables on one page; the season belongs to the "Season YYYY-YY"
   line printed above each table, found by position.
"""

import re
from pathlib import Path

import pandas as pd
import pdfplumber

YEAR_LABEL = re.compile(r"^\d{4}-\d{2}$")
SEASON_LABEL = re.compile(r"Season (\d{4}-\d{2})")
ANNEX_II_COLUMNS = ["s_no", "mill_name", "district_name", "due_cr", "paid_cr", "balance_cr",
                    "paid_pct"]  # fmt: skip


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())


def parse_q324_annexure_i(pdf_path: Path, expected_districts: int | None = 75) -> pd.DataFrame:
    """District cane yield from Annexure I, in long form, all text.

    Returns one row per (district, crop year): s_no, district_name, crop_year_label
    ("2012-13"), yield_kg_per_ha_raw (digits, "-" or ""), `_page`, `_source_file`.
    Raises ValueError if the year headers differ between pages, a row has the wrong number
    of cells, or (with expected_districts) the serials are not 1..75.
    """
    pdf_path = Path(pdf_path)
    years: list[str] | None = None
    records: list[dict[str, str | int]] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for rows in page.extract_tables():
                cleaned = [[_clean(c) for c in row] for row in rows]
                header_at = next(
                    (i for i, r in enumerate(cleaned) if "District" in r and "2012-13" in r), None
                )
                if header_at is None:
                    continue  # not Annexure I (e.g. Annexure II's tables)
                header = cleaned[header_at]
                district_col = header.index("District")
                year_cols = {i: h for i, h in enumerate(header) if YEAR_LABEL.match(h)}
                if years is None:
                    years = list(year_cols.values())
                elif list(year_cols.values()) != years:
                    raise ValueError(f"{pdf_path.name} p{page.page_number}: year headers changed")
                for row in cleaned[header_at + 1 :]:
                    serial = next((c for c in row[:district_col] if c), "")
                    if not serial.isdigit():
                        continue  # the "No." half of the header, or an empty band
                    for col, label in year_cols.items():
                        records.append(
                            {
                                "s_no": serial,
                                "district_name": row[district_col],
                                "crop_year_label": label,
                                "yield_kg_per_ha_raw": row[col],
                                "_page": page.page_number,
                            }
                        )
    if years is None or not records:
        raise ValueError(f"{pdf_path.name}: Annexure I (district yield table) not found")
    df = pd.DataFrame.from_records(records)
    df["_source_file"] = pdf_path.name

    serials = df["s_no"].astype(int).drop_duplicates()
    if not serials.is_monotonic_increasing or df.duplicated(["s_no", "crop_year_label"]).any():
        raise ValueError(f"{pdf_path.name}: serial numbers repeat or go backwards")
    if expected_districts is not None and serials.tolist() != list(
        range(1, expected_districts + 1)
    ):
        raise ValueError(f"{pdf_path.name}: expected districts 1..{expected_districts}")
    bad = ~df["yield_kg_per_ha_raw"].str.fullmatch(r"\d+|-|")
    if bad.any():
        raise ValueError(f"{pdf_path.name}: unexpected yield cells {df.loc[bad].head(3)}")
    if (df["district_name"] == "").any():
        raise ValueError(f"{pdf_path.name}: a row has no district name")
    text_cols = ["s_no", "district_name", "crop_year_label", "yield_kg_per_ha_raw"]
    return df.astype({c: "string" for c in text_cols})


def parse_q324_annexure_ii(pdf_path: Path) -> pd.DataFrame:
    """Mill-wise outstanding cane dues from Annexure II, all text.

    Returns one row per (season, mill): season ("2024-25"), the ANNEX_II_COLUMNS
    (₹ crore; paid_pct in %), `_page`, `_source_file`. The "TOTAL STATE (U.P.)" rows are
    state totals over all mills, not over the listed ones, so they are dropped.
    Raises ValueError if a table has no season label above it or its serials aren't 1..n.
    """
    pdf_path = Path(pdf_path)
    records: list[dict[str, str | int]] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            seasons = [
                (m["top"], SEASON_LABEL.match(m["text"]).group(1))  # type: ignore[union-attr]
                for m in page.search(SEASON_LABEL.pattern)
            ]
            for table in page.find_tables():
                rows = [[_clean(c) for c in r] for r in table.extract()]
                if not rows or "Sugar mills" not in rows[0][1]:
                    continue
                above = [s for top, s in seasons if top < table.bbox[1]]
                if not above:
                    raise ValueError(f"{pdf_path.name} p{page.page_number}: table without season")
                season = above[-1]  # the nearest label above the table
                body = [r for r in rows[1:] if r[0].isdigit() and r[1] != "2"]  # skip "1 2 3 …"
                if [int(r[0]) for r in body] != list(range(1, len(body) + 1)):
                    raise ValueError(f"{pdf_path.name} p{page.page_number}: serials not 1..n")
                for r in body:
                    records.append(
                        {
                            "season": season,
                            **dict(zip(ANNEX_II_COLUMNS, r, strict=True)),
                            "_page": page.page_number,
                        }
                    )
    if not records:
        raise ValueError(f"{pdf_path.name}: Annexure II (mill dues) not found")
    df = pd.DataFrame.from_records(records)
    df["_source_file"] = pdf_path.name
    return df.astype({c: "string" for c in ["season", *ANNEX_II_COLUMNS]})
