"""UP cane department key statistics (the whole one-page PDF, unchanged)."""

from pathlib import Path

import pandas as pd
import pytest

from up_siting.extract.upcane import MEASURES, parse_key_statistics

PDF = Path(__file__).parent / "fixtures" / "upcane" / "statistical_data_2025-26.pdf"


@pytest.fixture(scope="module")
def stats() -> pd.DataFrame:
    return parse_key_statistics(PDF)


def value(df: pd.DataFrame, measure: str, season: str) -> str:
    row = df[(df["measure"] == measure) & (df["season"] == season)]
    assert len(row) == 1
    return row["value_raw"].iloc[0]


def test_eight_measures_ten_seasons(stats: pd.DataFrame) -> None:
    assert len(stats) == 8 * 10
    assert set(stats["measure"]) == {m for m, _, _ in MEASURES.values()}
    assert stats["season"].iloc[0] == "2016-17" and stats["season"].iloc[-1] == "2025-26"


def test_letter_spaced_season_headers(stats: pd.DataFrame) -> None:
    # Printed "2 0 1 7-18" and "2 0 1 9 - 2 0".
    assert {"2017-18", "2019-20"} <= set(stats["season"])


def test_known_values(stats: pd.DataFrame) -> None:
    assert value(stats, "cane_production", "2024-25") == "2456.35"  # lakh t
    assert value(stats, "cane_crushed", "2024-25") == "956.09"
    assert value(stats, "sugar_recovery_with_b_heavy", "2024-25") == "9.67"
    assert value(stats, "operating_mills", "2024-25") == "122"
    assert value(stats, "sugar_recovery_without_b_heavy", "2016-17") == "-"  # not published


def test_reordered_rows_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    # If row 4 were not in lakh tonnes, the parser must refuse rather than mislabel it.
    import up_siting.extract.upcane as upcane

    patched = dict(upcane.MEASURES, **{"4": ("cane_crushed", "lakh_t", "(%)")})
    monkeypatch.setattr(upcane, "MEASURES", patched)
    with pytest.raises(ValueError, match="row 4"):
        upcane.parse_key_statistics(PDF)
