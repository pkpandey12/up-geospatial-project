"""Lok Sabha Q 324 parsers, tested on the question's annexure pages (pp. 3-6, unchanged)."""

from pathlib import Path

import pandas as pd
import pytest

from up_siting.extract.sansad import (
    ANNEX_II_COLUMNS,
    parse_q324_annexure_i,
    parse_q324_annexure_ii,
)

PDF = Path(__file__).parent / "fixtures" / "sansad" / "ls_q324_2025_annexures.pdf"


@pytest.fixture(scope="module")
def yields() -> pd.DataFrame:
    return parse_q324_annexure_i(PDF)


@pytest.fixture(scope="module")
def dues() -> pd.DataFrame:
    return parse_q324_annexure_ii(PDF)


def cell(df: pd.DataFrame, district: str, year: str) -> str:
    row = df[(df["district_name"] == district) & (df["crop_year_label"] == year)]
    assert len(row) == 1, (district, year)
    return row["yield_kg_per_ha_raw"].iloc[0]


def test_75_districts_times_12_years(yields: pd.DataFrame) -> None:
    assert len(yields) == 75 * 12
    assert yields["s_no"].drop_duplicates().tolist() == [str(i) for i in range(1, 76)]
    labels = yields["crop_year_label"].drop_duplicates().tolist()
    assert labels[0] == "2012-13" and labels[-1] == "2023-24" and len(labels) == 12


def test_split_header_on_first_page(yields: pd.DataFrame) -> None:
    # Page 1's header has an empty column after 2015-16 and the serial sits left of "Sl.":
    # columns found by header text, not position, so 2016-17 is still right.
    assert cell(yields, "Agra", "2015-16") == "46705"
    assert cell(yields, "Agra", "2016-17") == "53601"
    assert yields.loc[yields["district_name"] == "Agra", "s_no"].iloc[0] == "1"


def test_wrapped_name_and_late_row(yields: pd.DataFrame) -> None:
    # "Gautam Buddha / Nagar" wraps; Pilibhit's last value prints above its row in plain text.
    assert cell(yields, "Gautam Buddha Nagar", "2012-13") == "67193"
    assert cell(yields, "Pilibhit", "2023-24") == "80081"


def test_two_kinds_of_missing(yields: pd.DataFrame) -> None:
    assert cell(yields, "Agra", "2020-21") == "-"  # printed dash: not reported
    assert cell(yields, "Baghpat", "2023-24") == ""  # blank cell
    assert cell(yields, "Baghpat", "2022-23") == "89401"


def test_mill_dues_two_seasons(dues: pd.DataFrame) -> None:
    assert list(dues.columns) == ["season", *ANNEX_II_COLUMNS, "_page", "_source_file"]
    assert dues["season"].value_counts().to_dict() == {"2024-25": 26, "2023-24": 2}
    gola = dues[dues["mill_name"] == "Gola"].iloc[0]
    assert (gola["district_name"], gola["due_cr"], gola["balance_cr"]) == (
        "Lakhimpur",
        "506.82",
        "148.29",
    )
    # The "1 2 3 ... 7" column-number row and the state totals are not mills.
    assert not dues["mill_name"].isin(["2", ""]).any()
    assert not dues["s_no"].str.contains("TOTAL").any()


def test_season_comes_from_the_label_above_each_table(dues: pd.DataFrame) -> None:
    nawabganj = dues[dues["mill_name"] == "Nawabganj"].set_index("season")["due_cr"]
    assert nawabganj.to_dict() == {"2024-25": "39.45", "2023-24": "107.12"}


def test_excerpt_check_and_broken_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"expected districts 1\.\.76"):
        parse_q324_annexure_i(PDF, expected_districts=76)
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.3\n%%EOF\n")
    with pytest.raises(Exception):  # noqa: B017 - any error is fine, silence is not
        parse_q324_annexure_i(broken)
