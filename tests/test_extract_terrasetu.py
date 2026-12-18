"""TerraSetu groundwater parser: src/up_siting/extract/terrasetu.py (offline, from a fixture).

The fixture is synthetic: TerraSetu's markup with invented numbers and places, so the repo
holds no TerraSetu content (D-53).
"""

from pathlib import Path

import pytest

from up_siting.extract.terrasetu import _volume_mcm, district_slugs, parse_page


def test_parses_every_assessment_year(fixtures_dir: Path) -> None:
    page = (fixtures_dir / "terrasetu" / "district_synthetic.html").read_bytes()
    table = parse_page(page)
    assert list(table["year"]) == [2009, 2013, 2017, 2020, 2022, 2023, 2024, 2025]
    assert set(table["place"]) == {"Sampleganj, Uttar Pradesh"}
    latest = table.iloc[-1]
    assert (latest["stage_pct"], latest["category"]) == (99.5, "Critical")
    # "1.2 billion m³" and "1,206 million m³" on the page
    assert (latest["extraction_mcm"], latest["safe_limit_mcm"]) == (1200.0, 1206.0)
    # 2017 has a stage but no volumes on the page ("–").
    y2017 = table[table["year"] == 2017].iloc[0]
    assert y2017["stage_pct"] == 101.5
    assert y2017[["extraction_mcm", "safe_limit_mcm"]].isna().all()


def test_district_links_and_units(fixtures_dir: Path) -> None:
    page = (fixtures_dir / "terrasetu" / "district_synthetic.html").read_bytes()
    assert district_slugs(page) == ["sampleganj", "test-nagar"]
    assert _volume_mcm("46.9 billion m³") == pytest.approx(46900.0)
    assert _volume_mcm("953 million m³") == 953.0
    assert _volume_mcm("–") is None


def test_a_changed_page_fails_loudly() -> None:
    page = b"<title>X groundwater level</title><table><tr><th>Year</th><th>Depth</th></tr></table>"
    with pytest.raises(ValueError, match="unexpected table header"):
        parse_page(page)
