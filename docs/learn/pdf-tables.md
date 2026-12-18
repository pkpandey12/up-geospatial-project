# Extracting tables from PDFs (pdfplumber)

**What it is.** pdfplumber reads a PDF's drawing instructions: characters with x/y
positions, lines and rectangles. It reconstructs words and tables from them. A PDF has **no
table structure**, only text placed at coordinates, so every table extractor is a set of
heuristics.

**Why here.** Indian government data often comes only as PDF: the LGD list, circle-rate
schedules (*mulyankan suchi*), tariff orders. Worked examples: `src/up_siting/extract/lgd.py`
(hard: zebra stripes) and `cgwb.py` / `sansad.py` (ruled tables, below).

## Concepts that matter

1. **Text-based vs scanned.** If `page.extract_text()` returns text, it's text-based. Scanned
   PDFs are images and need OCR (a different tool; flag it as a decision).
2. **Coordinates.** `x0, x1, top, bottom` in points (1/72 inch), origin top-left.
   `page.extract_words()` is the ground truth to debug with.
3. **Table strategies.** `"lines"` (default) uses drawn lines/rectangles; `"text"` infers
   columns/rows from text alignment; `"explicit"` takes your own x/y lines. Mix them per axis.
4. **The LGD trap: zebra striping.** Shaded rows are rectangles, so the "lines" strategy
   sees each shaded row as its own table and **silently skips every white row**. Count your
   rows against a known total (75), always.
5. **Recipe used for LGD**: column edges from the bordered header → `explicit` verticals +
   `text` horizontals → stitch continuation lines (empty first cell) onto the record above,
   **across page breaks** → map printed headers to names → fail on unknown headers.
6. **Keep everything as text** in the extractor (leading zeros, `'000'` codes). Cast and clean
   in the next step, where it's visible and tested.
7. **Garbage characters.** Fonts without a Unicode map produce NULs or private-use
   characters (Mirzapur's local name → `\x00` × 9). Detect with `unicodedata.category(ch) == "Cc"`.
8. **Hindi headers/values.** Normalise Unicode (NFKC) before comparing; Devanagari vowel signs
   are combining marks, so don't strip them with `\W` regexes.

## CGWB and Lok Sabha: what differs from LGD

Session 3 parsed four more government PDFs (`extract/cgwb.py`, `sansad.py`, `dfpd.py`,
`upcane.py`). They are easier than LGD in one way and harder in others.

1. **Ruled tables just work.** All four draw every cell border, so the default `"lines"`
   strategy (`page.find_tables()`) finds the cells. No zebra trap, no explicit edges.
2. **Pick the table by its header text, not its position.** A page can hold two tables (Q 324
   Annex II has one per season; the CGWB annexures repeat a two-row header on every page).
   Match a header row that contains known words ("Recharge Worthy", "Stage of Ground") and
   take the rows under it.
3. **Locate columns by label, not index.** Q 324's year columns are found by their year text;
   the serial is "the first non-empty cell left of District". A new column won't shift them.
4. **Context lives outside the table.** Q 324 prints "Season 2023-24" as a line above each
   table: `page.search()` finds it and its `top` says which table it belongs to.
5. **Check against the publisher's own totals.** CGWB prints a "Total Ham" row: the parser sums
   every column and fails if it's off by more than 1 ham. DFPD's loan total and serials 1..1212
   do the same job. A missing row can't hide.
6. **Legacy Hindi fonts (Krutidev).** The cane department's PDF prints Hindi as Latin letters
   (`yk[k gsDVs;j` is "lakh hectare"). Don't translate; key each row by its serial plus that
   exact unit string, and fail if either changes.
7. **Slow pages.** The 2024 CGWB report is 350 pages; `find_tables` costs ~0.1 s a page.
   Parse every annexure in one pass over the pages, not one pass per annexure.
8. **The district isn't always a column.** DFPD writes it inside the unit name
   ("…, Distt. Bijnor"). Extract with rules (a "Distt" marker first, then text after the first
   comma), log *how* each match was made, and accept that most rows have none (DQ-021).

## Commands you'll run

```python
import pdfplumber

pdf = pdfplumber.open(path)
page = pdf.pages[0]
page.extract_words()[:20]  # positions
page.find_tables()  # what "lines" finds
page.extract_table({"vertical_strategy": "text", "horizontal_strategy": "text"})
page.to_image(resolution=100).debug_tablefinder().save("debug.png")  # see what it detected
```

## Common mistakes

- Trusting `extract_tables()` without a row-count check.
- Hard-coding x coordinates: derive them from the header so a slightly different layout still works.
- Fixing values by hand in the PDF output. Fix the parser, or record it as a data-quality issue.

## Interview question

- *How would you make a PDF-scraping pipeline robust to the publisher changing the layout?*
  (Validate headers against an expected list and fail loudly; assert row counts and key
  uniqueness; keep raw files and parser version so you can re-run; alert, don't guess.)
