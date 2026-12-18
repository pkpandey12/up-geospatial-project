"""Parse the UP cane department's one-page "key statistics" table (Statistical Data 2025-26).

The file (`Statistical Data  2025-26.pdf`, upcane.gov.in) is a ruled table: one row per
measure (cane area, yield, production, cane crushed, sugar, recovery, operating mills), one
column per season from 2016-17. It is the only `sugar_mills` file with a table; the others
are charts of the same numbers. It is **state-level**: there is no mill-wise list.

What's special:

1. **Krutidev text.** The Hindi labels are typed in the legacy Krutidev font, so the PDF
   holds Latin letters that only look Hindi on screen ("xUuk isjkbZ" is गन्ना पेराई, cane
   crushed). They can't be matched as Hindi. We key rows by their printed serial (1-8) and
   check each row's *unit* cell, also Krutidev, against the expected string, so a reordered
   table fails instead of mislabelling a row.
2. Season headers are letter-spaced in places ("2 0 1 7-18"): spaces are removed.
3. "-" means not published (recovery without B-heavy before 2018-19).
"""

from pathlib import Path

import pandas as pd
import pdfplumber

# serial -> (measure id, unit, the unit cell as printed in Krutidev)
MEASURES = {
    "1": ("cane_area", "lakh_ha", "yk[k gsDVs;j"),
    "2": ("cane_yield", "t_per_ha", "Vu@gsDVs;j"),
    "3": ("cane_production", "lakh_t", "yk[k Vu"),
    "4": ("cane_crushed", "lakh_t", "yk[k Vu"),
    "5": ("sugar_production", "lakh_t", "yk[k Vu"),
    "6": ("sugar_recovery_without_b_heavy", "pct", "(%)"),
    "7": ("sugar_recovery_with_b_heavy", "pct", "(%)"),
    "8": ("operating_mills", "count", "la[;k"),
}


def parse_key_statistics(pdf_path: Path) -> pd.DataFrame:
    """Long table: one row per (measure, season), all text.

    Columns: measure, unit, season ("2024-25"), value_raw (number or "-"), `_source_file`.
    Raises ValueError if a serial is missing, a unit cell differs, or a season label is odd.
    """
    pdf_path = Path(pdf_path)
    with pdfplumber.open(pdf_path) as pdf:
        tables = [t for page in pdf.pages for t in page.extract_tables()]
    if len(tables) != 1:
        raise ValueError(f"{pdf_path.name}: expected one table, found {len(tables)}")
    rows = [[" ".join((c or "").split()) for c in r] for r in tables[0]]
    seasons = [h.replace(" ", "") for h in rows[0][3:]]
    if not all(len(s) == 7 and s[4] == "-" for s in seasons):
        raise ValueError(f"{pdf_path.name}: unexpected season headers {seasons}")

    by_serial = {r[0]: r for r in rows[2:]}  # rows[1] is the column-number row "1 2 3 ..."
    records = []
    for serial, (measure, unit, printed_unit) in MEASURES.items():
        row = by_serial.get(serial)
        if row is None:
            raise ValueError(f"{pdf_path.name}: row {serial} ({measure}) missing")
        if row[2] != printed_unit:
            raise ValueError(f"{pdf_path.name}: row {serial} unit {row[2]!r}, not {printed_unit!r}")
        for season, value in zip(seasons, row[3:], strict=True):
            records.append({"measure": measure, "unit": unit, "season": season, "value_raw": value})
    df = pd.DataFrame.from_records(records)
    df["_source_file"] = pdf_path.name
    return df.astype("string")
