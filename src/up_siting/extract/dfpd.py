"""Parse DFPD's list of ethanol projects approved for interest subvention (2018-2022).

PDF-table pattern again (worked example `extract/lgd.py`). The file,
`annexure-dir-sug-I.pdf`, is one ruled table over 42 pages: 1,212 proposals from every
state, with a "Total" row at the end.

What needs care:

1. **No district column.** The district is sometimes inside the unit name ("M/S Tikaula
   Sugar Mills Ltd, Distt- Muzaffarnagar, Uttar Pradesh"), often not ("Dsk Foods Private
   Limited"). The parser keeps the name as printed; finding a district in it is the loader's
   job (EDA 14), and only where the match is unambiguous.
2. **Capacity is not always a number**: "Boiler for existing 45 KLPD" is a boiler for an
   existing plant, not new capacity. Kept as text; the loader decides.
3. **Wrapped cells** ("Dual feed\\n(Molasses/Grain)") are joined with a space.
4. **Fail loudly** on a changed header, serials that aren't 1..n, or a loan column that
   doesn't add up to the printed total.
"""

import re
from pathlib import Path

import pandas as pd
import pdfplumber

from up_siting.common.names import normalise_name

EXPECTED_PROPOSALS = 1212

HEADER_TO_COLUMN = {
    "S.No.": "s_no",
    "State": "state",
    "Name of Distillery Unit": "unit_name",
    "Project Approved under Scheme": "scheme_round",
    "Proposed feedstock": "feedstock",
    "Proposed capacity (in KLPD)": "capacity_klpd_raw",
    "Loan amount recommended by DFPD(in Cr. Rs.)": "loan_cr",
}
COLUMNS = list(HEADER_TO_COLUMN.values())


def _clean(cell: str | None) -> str:
    return " ".join((cell or "").split())


def parse_dfpd_ethanol_projects(
    pdf_path: Path, expected_rows: int | None = EXPECTED_PROPOSALS
) -> pd.DataFrame:
    """All approved proposals (every state), all text.

    Returns COLUMNS plus `_page` and `_source_file`, one row per proposal.
    expected_rows: 1,212 for the whole file (then serials must be 1..1212 and the loan
    column must add up to the printed total within ₹0.5 crore); None for an excerpt.
    """
    pdf_path = Path(pdf_path)
    records: list[dict[str, str | int]] = []
    total_loan: str | None = None
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            for rows in page.extract_tables():
                cleaned = [[_clean(c) for c in r] for r in rows]
                header_at = next((i for i, r in enumerate(cleaned) if r[:1] == ["S.No."]), None)
                if header_at is None:
                    continue
                header = [h for h in cleaned[header_at] if h]  # trailing empty column
                if header != list(HEADER_TO_COLUMN):
                    raise ValueError(f"{pdf_path.name} p{page.page_number}: header {header}")
                for row in cleaned[header_at + 1 :]:
                    cells = row[: len(COLUMNS)]
                    if cells[0].isdigit():
                        records.append(
                            {**dict(zip(COLUMNS, cells, strict=True)), "_page": page.page_number}
                        )
                    elif cells[2] == "Total":
                        total_loan = cells[6]
    if not records:
        raise ValueError(f"{pdf_path.name}: no proposal rows found")
    df = pd.DataFrame.from_records(records)
    df["_source_file"] = pdf_path.name

    s_no = df["s_no"].astype(int)
    if not s_no.is_monotonic_increasing or s_no.duplicated().any():
        raise ValueError(f"{pdf_path.name}: serial numbers repeat or go backwards")
    if expected_rows is not None:
        if s_no.tolist() != list(range(1, expected_rows + 1)):
            raise ValueError(f"{pdf_path.name}: expected serials 1..{expected_rows}")
        if total_loan is None:
            raise ValueError(f"{pdf_path.name}: 'Total' row not found")
        summed = df["loan_cr"].astype(float).sum()
        if abs(summed - float(total_loan)) > 0.5:
            raise ValueError(f"{pdf_path.name}: loans sum to {summed:.2f}, total {total_loan}")
    return df.astype({c: "string" for c in COLUMNS})


# ------------------------------------------------------------------ district from unit name
_DISTT = re.compile(r"\bDist(?:t|rict)?\b\s*[.:\-]*\s*", re.IGNORECASE)
_NOT_PLACE = re.compile(  # parentheses about the company or project, not a place
    r"\([^()]*\b(?:unit of|expansion|group|boiler|amend|conversion)\b[^()]*\)", re.IGNORECASE
)


def _ngrams(words: list[str], max_n: int = 3) -> list[str]:
    return [
        " ".join(words[i : i + n]) for n in range(1, max_n + 1) for i in range(len(words) - n + 1)
    ]


def district_from_unit_name(unit_name: str, name_map: pd.DataFrame) -> tuple[str, int | None, str]:
    """Find the district named in a DFPD unit name, only where it is unambiguous.

    Inputs:  unit_name as printed; name_map, dbt/seeds/district_name_map.csv
             (columns alias_normalised, lgd_district_code).
    Returns: (matched_text, lgd_district_code or None, how) where `how` is
             "distt_marker"   a district right after "Distt."/"Dist-" (strongest),
             "location_part"  a district in the text after the first comma (the address),
             "ambiguous"      two or more different districts found: no code,
             "none"           nothing found.
    Rules, and why:
      * The company name (before the first comma) is never searched: "Balrampur Chini Mills"
        and "Shravasti Kisan Sahkari Chini Mills" are company names, and their plants are in
        other districts (Maizapur is in Gonda; that Shravasti mill is at Nanpara, Bahraich).
      * Parentheses about the company or the project ("A Unit Of ...", "(Expansion ...)")
        are dropped first; "(Mau)" or "(Amroha)" are kept, because they are places.
      * Words are matched as 1-3 word groups through the name map, never as substrings, so
        "Mau" can't match inside another word.
    """
    lookup = dict(
        zip(name_map["alias_normalised"].astype(str), name_map["lgd_district_code"], strict=True)
    )

    def find(text: str) -> dict[int, str]:
        words = re.findall(r"[A-Za-z]+", text)
        hits: dict[int, str] = {}
        for gram in _ngrams(words):
            code = lookup.get(normalise_name(gram) or "")
            if code is not None:
                hits.setdefault(int(code), gram)
        return hits

    text = _NOT_PLACE.sub(" ", unit_name)
    marker = _DISTT.search(text)
    if marker:
        after = re.split(r"[,(]", text[marker.end() :])[0]
        hits = find(after)
        if len(hits) == 1:
            code, gram = next(iter(hits.items()))
            return gram, code, "distt_marker"
    if "," not in text:
        return "", None, "none"
    hits = find(text.split(",", 1)[1])
    if len(hits) == 1:
        code, gram = next(iter(hits.items()))
        return gram, code, "location_part"
    if len(hits) > 1:
        return " / ".join(hits.values()), None, "ambiguous"
    return "", None, "none"
