"""UPSIDA Land Bank export reader, on a trimmed copy of a real export (header, 3 plots, pager)."""

from pathlib import Path

import pytest

from up_siting.extract.upsida import KEEP, parse_upsida_plots

XLS = Path(__file__).parent / "fixtures" / "upsida" / "upsida_plots_excerpt.xls"


def test_reads_plots_and_skips_pager() -> None:
    df = parse_upsida_plots(XLS)
    assert list(df.columns) == [*KEEP, "_source_file"]
    assert df["s_no"].tolist() == ["1", "2", "3"]  # the pager row ("1 2 3 4") is not a plot
    first = df.iloc[0]
    assert first["regional_office"] == "AGRA"  # a regional office, not the district
    assert first["industrial_area"] == "Kosi Kalan"  # Kosi Kalan is in Mathura district
    assert (first["price_inr_per_sqm"], first["plot_size_sqm"]) == ("3350.00", "994.00")
    assert first["total_cost_inr"] == "3807020"  # inside a <span>: text still found


def test_gis_plot_id_from_the_link() -> None:
    df = parse_upsida_plots(XLS)
    assert df["gis_plot_id"].tolist() == ["136135E-7/B2", "136135E-122", "136135C-252"]


def test_changed_header_fails(tmp_path: Path) -> None:
    changed = tmp_path / "changed.xls"
    changed.write_text(
        XLS.read_text(encoding="utf-8").replace("Plot Number", "Plot No"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unexpected grid header"):
        parse_upsida_plots(changed)
