"""DFPD distillery list (pages 1, 20 and 42 of 42) and the district finder for unit names."""

from pathlib import Path

import pandas as pd
import pytest

from up_siting.common.paths import SEEDS_DIR
from up_siting.extract.dfpd import COLUMNS, district_from_unit_name, parse_dfpd_ethanol_projects

PDF = Path(__file__).parent / "fixtures" / "dfpd" / "dfpd_annexure_excerpt.pdf"


@pytest.fixture(scope="module")
def projects() -> pd.DataFrame:
    return parse_dfpd_ethanol_projects(PDF, expected_rows=None)


@pytest.fixture(scope="module")
def name_map() -> pd.DataFrame:
    return pd.read_csv(SEEDS_DIR / "district_name_map.csv")


def test_rows_and_columns(projects: pd.DataFrame) -> None:
    # Excerpt pages hold serials 1-28, 551-579 and 1189-1212 (+ the "Total" row, dropped).
    assert len(projects) == 28 + 29 + 24
    assert list(projects.columns) == [*COLUMNS, "_page", "_source_file"]
    assert projects["s_no"].iloc[-1] == "1212"


def test_wrapped_cells_and_text_capacity(projects: pd.DataFrame) -> None:
    by_sno = projects.set_index("s_no")
    assert by_sno.loc["1", "capacity_klpd_raw"] == "Boiler for existing 45 KLPD"  # not capacity
    assert by_sno.loc["1212", "feedstock"] == "Dual feed (Molasses/Grain)"  # wrapped
    assert by_sno.loc["1212", "unit_name"].endswith("Bio Fuels And Spirits")  # wrapped name
    assert by_sno.loc["551", "unit_name"] == "Dsk Foods Private Limited"


def test_whole_file_checks_reject_an_excerpt() -> None:
    with pytest.raises(ValueError, match=r"expected serials 1\.\.1212"):
        parse_dfpd_ethanol_projects(PDF)


@pytest.mark.parametrize(
    ("unit_name", "expected_code", "how"),
    [
        ("M/S Tikaula Sugar Mills Ltd, Distt- Muzaffarnagar, Uttar Pradesh", 172, "distt_marker"),
        (
            "M/S Triveni Engineering & Industries Ltd, Hasanpur, Dist- Amroha, Uttar Pradesh",
            154,
            "distt_marker",
        ),
        ("M/S Kisan Sahkari Chini Mills Ltd, Ghosi (Mau) , Uttar Pradesh", 168, "location_part"),
        ("Ms/ Wave Industries Pvt. Ltd., Distt. Jp Nagar, Up", 154, "distt_marker"),  # alias
        ("M/S Uttam Sugar Mills Ltd, Pudrikhurd, Distt. Bijnore, Up", 132, "distt_marker"),
        # The company name is never searched: these plants are not in Balrampur / Shrawasti.
        ("Maizapur Chini Mills (A Unit Of Balrampur Chini Mills Ltd.)", None, "none"),
        ("Balrampur Chini Mills Limited", None, "none"),
        ("M/S Shravasti Kisan Sahkari Chini Mills Ltd. Nanpara, Uttar Pradesh", None, "none"),
        # "(A Unit Of Balrampur ...)" is dropped, so only the address is left.
        (
            "M/S Gularia Chini Mills(A Unit Of Balrampur Chini Mills Ltd), Lakhimpur Kheri, Up",
            159,
            "location_part",
        ),
        ("X Ltd, Meerut and Bijnor plants", None, "ambiguous"),
        ("Dsk Foods Private Limited", None, "none"),
    ],
)
def test_district_from_unit_name(
    unit_name: str, expected_code: int | None, how: str, name_map: pd.DataFrame
) -> None:
    _, code, found_how = district_from_unit_name(unit_name, name_map)
    assert (code, found_how) == (expected_code, how)
