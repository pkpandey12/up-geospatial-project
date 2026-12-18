"""Read UPSIDA Land Bank ("PropertyHub") plot exports into a table.

The site's "Export to Excel" button saves the page's HTML with an `.xls` extension, so the
files are HTML, not spreadsheets: Excel opens them, `pd.read_excel` does not. This reader
uses only the standard library's `html.parser` (pandas' `read_html` would need lxml or
html5lib, which the project doesn't install).

The plot grid is the table with `id="grdPlotData"`. Inside it: a header row (`<th>`), one
row per plot (`<td>`), and a last row that holds a nested pager table ("1 2 3 4"), which is
skipped because its cells belong to the nested table, not to the grid.

Each plot's "GIS" link carries `UNIQUEPLOTID=...`: kept as `gis_plot_id`, a better key than
the printed plot number (DQ-014 found 9 repeated (area, plot number) pairs).
Everything stays text; the loader (EDA 16) casts.
"""

import re
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

GRID_ID = "grdPlotData"
HEADER_TO_COLUMN = {
    "S.No": "s_no",
    "District": "regional_office",  # UPSIDA's regional office, NOT the revenue district
    "Industrial Area Name": "industrial_area",
    "Estimate Price(Per SQMTR)": "price_inr_per_sqm",
    "Plot Number": "plot_number",
    "Available Plot Size (SQMTR)": "plot_size_sqm",
    "Total Estimated Cost (In Rupee)": "total_cost_inr",
    "Land Locator": "land_locator",
    "Book Now": "book_now",
}
KEEP = ["s_no", "regional_office", "industrial_area", "price_inr_per_sqm", "plot_number",
        "plot_size_sqm", "total_cost_inr", "gis_plot_id"]  # fmt: skip
_PLOT_ID = re.compile(r"UNIQUEPLOTID=([^&\"']+)")


class _GridParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str | None] = []  # id of each open <table>
        self.rows: list[list[tuple[str, str]]] = []  # [(text, first href)] per cell
        self.header: list[str] = []
        self._cell: list[str] | None = None
        self._href = ""
        self._is_th = False

    def _in_grid(self) -> bool:
        return bool(self.stack) and self.stack[-1] == GRID_ID

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "table":
            self.stack.append(a.get("id"))
        elif tag == "tr" and self._in_grid():
            self.rows.append([])
        elif tag in ("td", "th") and self._in_grid():
            self._cell, self._href, self._is_th = [], "", tag == "th"
        elif tag == "a" and self._cell is not None and not self._href:
            self._href = a.get("href") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "table" and self.stack:
            self.stack.pop()
        elif tag in ("td", "th") and self._cell is not None and self._in_grid():
            text = " ".join("".join(self._cell).split())
            if self._is_th:
                self.header.append(text)
            elif self.rows:
                self.rows[-1].append((text, self._href))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None and self._in_grid():
            self._cell.append(data)


def parse_upsida_plots(path: Path) -> pd.DataFrame:
    """One row per available plot in one export file, all text.

    Columns: KEEP (see HEADER_TO_COLUMN for what each printed header became) plus
    `_source_file`. Raises ValueError if the grid is missing, its header differs, or a row
    has the wrong number of cells.
    """
    path = Path(path)
    parser = _GridParser()
    parser.feed(path.read_text(encoding="utf-8", errors="strict"))
    if parser.header != list(HEADER_TO_COLUMN):
        raise ValueError(f"{path.name}: unexpected grid header {parser.header}")
    records = []
    for cells in parser.rows:
        if len(cells) <= 1:
            continue  # the header row (th only), or the pager row: one cell holding a table
        if len(cells) != len(HEADER_TO_COLUMN):
            raise ValueError(f"{path.name}: row with {len(cells)} cells: {cells[:3]}")
        record = {
            col: text for col, (text, _) in zip(HEADER_TO_COLUMN.values(), cells, strict=True)
        }
        match = _PLOT_ID.search(cells[7][1])  # the "GIS" link in the Land Locator cell
        record["gis_plot_id"] = match.group(1) if match else ""
        records.append(record)
    if not records:
        raise ValueError(f"{path.name}: no plot rows")
    df = pd.DataFrame.from_records(records)[KEEP]
    df["_source_file"] = path.name
    return df.astype({c: "string" for c in KEEP})
