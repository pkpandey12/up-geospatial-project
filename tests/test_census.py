"""map_census2011_to_lgd (Sage's TODO): Census-2011-keyed sources onto the LGD spine (DQ-015)."""

import pandas as pd
import pytest

from up_siting.common.census import map_census2011_to_lgd
from up_siting.common.paths import SEEDS_DIR

pytestmark = pytest.mark.todo


@pytest.fixture(scope="module")
def seeds() -> tuple[pd.DataFrame, pd.DataFrame]:
    spine = pd.read_csv(SEEDS_DIR / "lgd_district_spine.csv")
    name_map = pd.read_csv(SEEDS_DIR / "district_name_map.csv")
    return spine, name_map


@pytest.fixture
def livestock_like() -> pd.DataFrame:
    # Shaped like the 20th Livestock Census CSV (ref_district_id = Census 2011 code).
    return pd.DataFrame(
        {
            "ref_district_id": [151, 146, 175, 663, 999],
            "district_name": ["Pilibhit", "Agra", "Allahabad", "Amethi", "Nowhere"],
            "cattle": [1, 2, 3, 4, 5],
        },
        index=[10, 11, 12, 13, 14],  # a non-default index must survive
    )


def run(df: pd.DataFrame, seeds: tuple[pd.DataFrame, pd.DataFrame]):
    spine, name_map = seeds
    return map_census2011_to_lgd(df, "ref_district_id", "district_name", spine, name_map)


def test_151_is_pilibhit_not_jalaun(livestock_like, seeds) -> None:
    mapped, _ = run(livestock_like, seeds)
    row = mapped.loc[mapped["district_name"] == "Pilibhit"].iloc[0]
    assert row["lgd_district_code"] == 173  # Pilibhit. LGD code 151 is Jalaun.
    assert row["lgd_match"] == "census_2011_code"


def test_old_name_still_maps_by_code(livestock_like, seeds) -> None:
    mapped, _ = run(livestock_like, seeds)
    allahabad = mapped.loc[mapped["district_name"] == "Allahabad"].iloc[0]
    assert allahabad["lgd_district_code"] == 120  # Prayagraj, via Census code 175


def test_post_2011_district_by_name(livestock_like, seeds) -> None:
    mapped, _ = run(livestock_like, seeds)
    amethi = mapped.loc[mapped["district_name"] == "Amethi"].iloc[0]
    assert amethi["lgd_district_code"] == 640
    assert amethi["lgd_match"] == "name"


def test_unmatched_rows_and_shape(livestock_like, seeds) -> None:
    before = livestock_like.copy()
    mapped, unmatched = run(livestock_like, seeds)
    assert len(mapped) == len(livestock_like)
    assert mapped.index.tolist() == [10, 11, 12, 13, 14]
    assert str(mapped["lgd_district_code"].dtype) == "Int64"
    assert unmatched["district_name"].tolist() == ["Nowhere"]
    pd.testing.assert_frame_equal(livestock_like, before)  # input untouched


def test_code_zero_never_joins(seeds) -> None:
    # LGD prints "000" for the four post-2011 districts (the spine stores it as blank): a
    # source row with code 0 or no code must not pick one of them.
    df = pd.DataFrame(
        {"ref_district_id": [0, None], "district_name": [None, None], "cattle": [1, 2]}
    )
    mapped, unmatched = run(df, seeds)
    assert mapped["lgd_district_code"].isna().all() and len(unmatched) == 2
