"""Parse CGWB groundwater assessment tables (block grain) out of their PDFs.

Second instance of the PDF-table pattern (the worked example is `extract/lgd.py`). Read
docs/learn/pdf-tables.md, section "CGWB: what differs from LGD", for the comparison.

Three tables, all of "assessment units" (blocks plus 11 city units; 836 in UP):

* `parse_gwra2025_categories`: CGWB's all-India GWRA-2025 block categorisation, 2025.
  Category only (no stage %).
* `parse_gwre2024_annexures`, from "Dynamic Ground Water Resources of Uttar Pradesh 2024":
  Annexure IV (recharge, annual extractable resource) and Annexure V (extraction by use,
  stage of extraction %, category), 2024.

(The download card called the 2024 table "Annexure VII". In the report, VII is water
quality; stage of extraction and category are in **Annexure V**.)

Why this is simpler than LGD: these tables are drawn with a rectangle per cell and no
zebra shading, so pdfplumber's default `find_tables()` ("lines" strategy) finds every row.
What still needs care:

1. **Pick the right table on the page.** Header cells that wrap are sometimes drawn as
   small tables of their own, and one page holds the end of Annexure IV *and* the start of
   Annexure V. We take the table whose header row has the expected column names.
2. **Wrapped cells** come back with "\\n" inside ("Gautam Buddha\\nNagar"): join with a space.
3. **Fail loudly** on an unexpected header, a repeated or out-of-order serial number, and,
   when the whole annexure is parsed, a row count or column total that disagrees with the
   report's own printed totals.
4. **Everything stays text**, as in LGD. Casting happens in the loader notebook (EDA 12),
   where it's visible and asserted.
"""

from pathlib import Path

import pandas as pd
import pdfplumber

UP_ASSESSMENT_UNITS = 836  # "Total No. of Assessed Units 836" (UP report 2024, at a glance)

# GWRA-2025: printed header -> column name
GWRA2025_HEADER = {
    "S. No.": "s_no",
    "State": "state",
    "District": "district_name",
    "Assessment Unit Name": "assessment_unit",
    "Categorization": "category",
}

ANNEX_IV_COLUMNS = [
    "s_no",
    "district_name",
    "assessment_unit",
    "recharge_worthy_area_ha",
    "total_annual_recharge_ham",
    "natural_discharge_ham",
    "annual_extractable_ham",
]
ANNEX_V_COLUMNS = [
    "s_no",
    "district_name",
    "assessment_unit",
    "extraction_irrigation_ham",
    "extraction_industrial_ham",
    "extraction_domestic_ham",
    "extraction_total_ham",
    "stage_of_extraction_pct",
    "category",
]


def _clean(cell: str | None) -> str:
    """None -> ""; wrapped lines joined with one space; outer spaces trimmed."""
    return " ".join((cell or "").split())


def _tables_with_header(page: pdfplumber.page.Page, must_contain: list[str]) -> list[list[list]]:
    """Every ruled table on the page whose first row mentions all of `must_contain`."""
    found = []
    for table in page.find_tables():
        rows = table.extract()
        header = " ".join(_clean(c) for c in rows[0]) if rows else ""
        if all(word in header for word in must_contain):
            found.append(rows)
    return found


def _check_serials(df: pd.DataFrame, name: str, expected: int | None) -> None:
    """Serial numbers must increase by exactly 1 (whole file) or at least strictly (excerpt)."""
    s_no = df["s_no"].astype(int)
    if not s_no.is_monotonic_increasing or s_no.duplicated().any():
        raise ValueError(f"{name}: serial numbers repeat or go backwards (rows doubled?)")
    if expected is not None and s_no.tolist() != list(range(1, expected + 1)):
        raise ValueError(f"{name}: expected serials 1..{expected}, got {len(s_no)} rows")


# ------------------------------------------------------------------ GWRA-2025 (India)
def parse_gwra2025_categories(pdf_path: Path, state: str = "UTTAR PRADESH") -> pd.DataFrame:
    """Block categories for one state from CGWB's all-India GWRA-2025 categorisation PDF.

    Returns one row per assessment unit of `state` (matched case-insensitively), all text:
    s_no (the all-India serial), state, district_name, assessment_unit, category, plus
    `_page` and `_source_file`. Raises ValueError on an unexpected header, on serials that
    repeat or go backwards, or if the state has no rows.
    """
    pdf_path = Path(pdf_path)
    records: list[dict[str, str | int]] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for rows in page.extract_tables():
                # Row 0 may be the "GWRA - 2025" title band; the header is the row with "State".
                header_at = next(
                    (i for i, r in enumerate(rows) if "State" in [_clean(c) for c in r]), None
                )
                if header_at is None:
                    continue
                header = [_clean(c) for c in rows[header_at]]
                if header != list(GWRA2025_HEADER):
                    raise ValueError(f"{pdf_path.name} p{page.page_number}: header {header}")
                for row in rows[header_at + 1 :]:
                    cells = dict(zip(GWRA2025_HEADER.values(), map(_clean, row), strict=True))
                    if cells["state"].casefold() == state.casefold() and cells["s_no"].isdigit():
                        records.append({**cells, "_page": page.page_number})
    if not records:
        raise ValueError(f"{pdf_path.name}: no rows for state {state!r}")
    df = pd.DataFrame.from_records(records)
    df["_source_file"] = pdf_path.name
    _check_serials(df, pdf_path.name, expected=None)  # all-India serials: no fixed range
    return df.astype({c: "string" for c in GWRA2025_HEADER.values()})


# ------------------------------------------------------------------ UP report 2024
# Each annexure: words its header must contain, output columns, which cells to keep.
ANNEXURES = {
    # IV: only the area and the last three columns (total recharge, natural discharge,
    # extractable resource) are kept: the recharge components in between have a split
    # header that pdfplumber spreads over two columns.
    "annexure_iv": (["Recharge Worthy", "Extractable"], ANNEX_IV_COLUMNS, [0, 1, 2, 3, -3, -2, -1]),
    "annexure_v": (["Stage of Ground", "Categorization"], ANNEX_V_COLUMNS, list(range(9))),
}


def parse_gwre2024_annexures(
    pdf_path: Path, expected_units: int | None = UP_ASSESSMENT_UNITS
) -> dict[str, pd.DataFrame]:
    """Annexures IV and V of "Dynamic Ground Water Resources of Uttar Pradesh 2024".

    Returns {"annexure_iv": ..., "annexure_v": ...}, one row per assessment unit each, text
    columns ANNEX_IV_COLUMNS / ANNEX_V_COLUMNS plus `_page` and `_source_file`.
    The 369-page report is read once (about 40 s): pdfplumber's character parsing, not
    table finding, is the slow part, so a text pre-filter per page would not help.

    expected_units: 836 for the whole report; then serials must run 1..836 and Annexure V's
    column sums must match its printed "Total Ham" row to within 1 ham. None for an excerpt
    (a test fixture): then only the order of serial numbers is checked.
    """
    pdf_path = Path(pdf_path)
    records: dict[str, list[dict[str, str | int]]] = {name: [] for name in ANNEXURES}
    totals: dict[str, list[str]] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for name, (must_contain, columns, pick) in ANNEXURES.items():
                for rows in _tables_with_header(page, must_contain):
                    for row in rows[1:]:
                        cells = [_clean(c) for c in row]
                        if cells[0].isdigit():
                            values = dict(zip(columns, [cells[i] for i in pick], strict=True))
                            records[name].append({**values, "_page": page.page_number})
                        elif cells[2].startswith("Total"):  # "Total Ham", "Total BCM"
                            totals[f"{name}: {cells[2]}"] = cells

    out = {}
    for name, (_, columns, _) in ANNEXURES.items():
        if not records[name]:
            raise ValueError(f"{pdf_path.name}: no {name} rows found")
        df = pd.DataFrame.from_records(records[name])
        df["_source_file"] = pdf_path.name
        _check_serials(df, f"{pdf_path.name} {name}", expected_units)
        if (df[["district_name", "assessment_unit"]] == "").any().any():
            raise ValueError(f"{pdf_path.name} {name}: a row has no district or unit name")
        out[name] = df.astype({c: "string" for c in columns})

    if expected_units is not None:  # the whole report: reconcile with its own totals
        printed_row = totals.get("annexure_v: Total Ham")
        if printed_row is None:
            raise ValueError(f"{pdf_path.name}: Annexure V's 'Total Ham' row not found")
        cols = ANNEX_V_COLUMNS[3:7]
        summed = out["annexure_v"][cols].astype(float).sum()
        for col, printed in zip(cols, printed_row[3:7], strict=True):
            if abs(float(printed) - summed[col]) > 1.0:
                raise ValueError(
                    f"{pdf_path.name}: {col} sums to {summed[col]:.2f}, report prints {printed}"
                )
    return out
