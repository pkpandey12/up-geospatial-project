"""CGWB block-table parsers, tested on page excerpts of the real PDFs.

Fixtures (tests/fixtures/cgwb/README.md): pages 80, 81 and 92 of the all-India GWRA-2025
categorisation (where UP starts, a middle page, where UP ends), and pages 278-279, 310-312
and 342 of the UP 2024 report (Annexure IV's start and end, the page where IV ends and V
starts, and V's last page with the printed totals). The whole-report checks (836 units,
totals reconcile) run in the loader notebook, EDA 12, on the real files.
"""

from pathlib import Path

import pandas as pd
import pytest

from up_siting.extract.cgwb import (
    ANNEX_IV_COLUMNS,
    ANNEX_V_COLUMNS,
    GWRA2025_HEADER,
    parse_gwra2025_categories,
    parse_gwre2024_annexures,
)

CGWB = Path(__file__).parent / "fixtures" / "cgwb"


@pytest.fixture(scope="module")
def gwra() -> pd.DataFrame:
    return parse_gwra2025_categories(CGWB / "gwra2025_blocks_excerpt.pdf")


@pytest.fixture(scope="module")
def annex() -> dict[str, pd.DataFrame]:
    return parse_gwre2024_annexures(CGWB / "gwre2024_up_annexures_excerpt.pdf", expected_units=None)


# ------------------------------------------------------------------ GWRA-2025
def test_gwra_keeps_only_up_rows(gwra: pd.DataFrame) -> None:
    # p80: Tripura until 5561, UP 5562-5600; p81: UP 5601-5670; p92: UP 6371-6397, then
    # Uttarakhand and West Bengal.
    assert len(gwra) == 39 + 70 + 27
    assert set(gwra["state"]) == {"UTTAR PRADESH"}
    assert gwra["s_no"].iloc[0] == "5562" and gwra["s_no"].iloc[-1] == "6397"


def test_gwra_columns_text_and_categories(gwra: pd.DataFrame) -> None:
    assert list(gwra.columns) == [*GWRA2025_HEADER.values(), "_page", "_source_file"]
    assert all(str(gwra[c].dtype) == "string" for c in GWRA2025_HEADER.values())
    assert set(gwra["category"]) <= {"safe", "semi_critical", "critical", "over_exploited"}


def test_gwra_known_rows(gwra: pd.DataFrame) -> None:
    by_unit = gwra.set_index(["district_name", "assessment_unit"])["category"]
    assert by_unit[("AGRA", "AGRA CITY")] == "over_exploited"
    assert by_unit[("AGRA", "AKOLA")] == "critical"  # over_exploited in 2024 (see below)
    assert by_unit[("SULTANPUR", "P.P. KANNAICHA")] == "safe"  # dots survive
    assert by_unit[("VARANASI", "VARANASI City")] == "over_exploited"  # case kept as printed


def test_gwra_state_without_rows_fails(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no rows for state"):
        parse_gwra2025_categories(CGWB / "gwra2025_blocks_excerpt.pdf", state="KERALA")


# ------------------------------------------------------------------ UP report 2024
def test_annexure_iv_rows_and_columns(annex: dict[str, pd.DataFrame]) -> None:
    iv = annex["annexure_iv"]
    assert list(iv.columns) == [*ANNEX_IV_COLUMNS, "_page", "_source_file"]
    # Fixture pages 1-4 hold serials 1-23, 24-48, 799-823 and 824-836.
    assert len(iv) == 23 + 25 + 25 + 13
    agra = iv.iloc[0]
    assert (agra["district_name"], agra["assessment_unit"]) == ("AGRA", "ACHHNERA")
    assert agra["annual_extractable_ham"] == "10647.03"


def test_annexure_iv_kept_the_right_columns(annex: dict[str, pd.DataFrame]) -> None:
    # recharge - natural discharge = extractable, on every row: proves the last three
    # columns were picked, not the split recharge-component columns before them.
    iv = annex["annexure_iv"]
    gap = (
        iv["total_annual_recharge_ham"].astype(float)
        - iv["natural_discharge_ham"].astype(float)
        - iv["annual_extractable_ham"].astype(float)
    )
    assert gap.abs().max() < 0.02


def test_annexure_v_starts_on_the_page_where_iv_ends(annex: dict[str, pd.DataFrame]) -> None:
    v = annex["annexure_v"]
    assert list(v.columns) == [*ANNEX_V_COLUMNS, "_page", "_source_file"]
    assert len(v) == 5 + 27 + 24
    assert v["_page"].iloc[0] == 4  # same page as Annexure IV's last rows
    assert annex["annexure_iv"]["_page"].iloc[-1] == 4


def test_annexure_v_known_rows(annex: dict[str, pd.DataFrame]) -> None:
    v = annex["annexure_v"].set_index(["district_name", "assessment_unit"])
    akola = v.loc[("AGRA", "AKOLA")]
    assert akola["stage_of_extraction_pct"] == "109.43"
    assert akola["category"] == "over_exploited"
    assert v.loc[("VARANASI", "VARANASI City"), "extraction_total_ham"] == "5214.32"


def test_stage_is_extraction_over_extractable(annex: dict[str, pd.DataFrame]) -> None:
    both = annex["annexure_v"].merge(annex["annexure_iv"], on="s_no")
    stage = both["extraction_total_ham"].astype(float) / both["annual_extractable_ham"].astype(
        float
    )
    assert (stage * 100 - both["stage_of_extraction_pct"].astype(float)).abs().max() < 0.01


def test_whole_report_checks_fail_on_an_excerpt() -> None:
    # With expected_units=836 the excerpt's serials (1-48, 799-836) must be rejected.
    with pytest.raises(ValueError, match=r"expected serials 1\.\.836"):
        parse_gwre2024_annexures(CGWB / "gwre2024_up_annexures_excerpt.pdf")


def test_unexpected_layout_fails_loudly(tmp_path: Path) -> None:
    not_a_pdf = tmp_path / "broken.pdf"
    not_a_pdf.write_bytes(b"%PDF-1.3\n%%EOF\n")
    with pytest.raises(Exception):  # noqa: B017 - any error is fine, silence is not
        parse_gwre2024_annexures(not_a_pdf, expected_units=None)
    with pytest.raises(Exception):  # noqa: B017
        parse_gwra2025_categories(not_a_pdf)
