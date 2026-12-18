"""UPSIDA industrial area -> district seed (Sage's TODO). Mirrors the dbt tests in
dbt/seeds/schema.yml until dbt arrives in Phase 3."""

import pandas as pd
import pytest

from up_siting.common.paths import SEEDS_DIR

pytestmark = pytest.mark.todo

SEED = SEEDS_DIR / "industrial_area_district.csv"
EVIDENCE = {"name_is_district", "upsida_page", "gis_map", "general_knowledge"}


@pytest.fixture(scope="module")
def seed() -> pd.DataFrame:
    if not SEED.is_file():
        raise NotImplementedError(
            "TODO(sage): build dbt/seeds/industrial_area_district.csv "
            "(start from data/interim/industrial_land/upsida_areas.csv, written by EDA 16)"
        )
    return pd.read_csv(SEED)


def test_columns_and_one_row_per_area(seed: pd.DataFrame) -> None:
    assert list(seed.columns) == [
        "regional_office", "industrial_area", "lgd_district_code", "evidence", "note"
    ]  # fmt: skip
    assert seed["industrial_area"].is_unique
    assert len(seed) == 102  # areas in the 18 Dec 2026 export (EDA 16 §3)


def test_every_code_is_a_district_of_the_spine(seed: pd.DataFrame) -> None:
    # dbt: not_null + relationships(to: ref('lgd_district_spine'), field: lgd_district_code)
    spine = pd.read_csv(SEEDS_DIR / "lgd_district_spine.csv")
    assert seed["lgd_district_code"].notna().all()
    assert set(seed["lgd_district_code"]) <= set(spine["lgd_district_code"])


def test_evidence_values(seed: pd.DataFrame) -> None:
    assert set(seed["evidence"]) <= EVIDENCE


def test_regional_office_is_not_the_district(seed: pd.DataFrame) -> None:
    # Kosi Kalan is filed under the AGRA office but lies in Mathura district (DQ-014).
    kosi = seed.loc[seed["industrial_area"] == "Kosi Kalan"].iloc[0]
    assert kosi["regional_office"] == "AGRA"
    assert kosi["lgd_district_code"] == 167  # Mathura
