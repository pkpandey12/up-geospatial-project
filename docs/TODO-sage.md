# Sage's TODO list

Everything here is yours to implement. Each item has the test that checks it.
`make todo` runs only these tests as honest pass/fail; `make test` shows them as `x`
(expected failure) until you implement them, so the main suite stays green.

Rules: read the docstring and pseudocode first, then the test. Ask for a **hint** before
asking for the answer. When an item passes, tick it and note anything you'd say about it
in an interview.

Difficulty: 1 = warm-up, 2 = needs thought, 3 = design work.

## Phase 1: EDA

*Refreshed 24 Dec 2026. Numbers match the standing list, [TODO.md](TODO.md), which also shows
what each item waits for. Start with S1–S5: small, and they unblock the notebooks.*

Phase 1 split: Claude loads each source into a tidy table at its own grain, LGD-keyed
where unambiguous (loader notebooks 10–16); you build the joins, the analysis and the cost
model. Order below = suggested order (ethanol first).

| ✓ | Item | File | Checked by | Practises | Diff. |
|---|---|---|---|---|---|
| ☐ S1 | **Review follow-up:** `map_to_lgd` must not modify `name_map`, must keep the input's index; replace `drop(..., inplace=True)` (deprecated in pandas 3) | `src/up_siting/common/names.py` | `tests/test_names.py::test_map_to_lgd_does_not_modify_name_map`, `::test_map_to_lgd_keeps_input_index` (strict xfail: delete the `xfail` line once they pass) | side effects, index alignment, pandas deprecations | 1 |
| ☐ S2 | `effective_input_ratio(raw_material, district_quality)`: the relative quality factor | `src/up_siting/profiles/derive.py` | `tests/test_profiles_derive.py::test_effective_input_ratio*` | guarding optional config, a modelling rule in code | 1 |
| ☐ S3 | `route_feedstock_tonnes(profile, tpd, route)`: feedstock for one ethanol route | `src/up_siting/profiles/derive.py` | `tests/test_profiles_derive.py::test_route_feedstock_*` | reuse, filtering config | 1 |
| ☐ S4 | `map_census2011_to_lgd(df, code_col, name_col, spine, name_map)`: Census 2011 code → LGD, by name for the post-2011 districts (DQ-015) | `src/up_siting/common/census.py` | `tests/test_census.py` (5 tests, incl. 151 → Pilibhit 173) | join keys that look alike but aren't, anti-joins, `validate=` | 2 |
| ☐ S5 | Alias for TerraSetu's `gautam-buddh-nagar` slug (DQ-016) | `dbt/seeds/district_aliases.csv` → rerun EDA 01 | `tests/test_notebooks.py` (seeds regenerate) | alias tables | 1 |
| ☐ S6 | EDA step 2: coverage audit (re-scoped: reads manifests + loader outputs) | `notebooks/eda/02_coverage.ipynb` | the `assert` cell at the end of each section | DuckDB over JSONL and Parquet, cross join, pivot, gap analysis | 2 |
| ☐ S7, S8, S10 | EDA steps 5–6: the district table (ethanol), coverage per column, redundancy. Session 3 added pseudocode + asserts for the D-45 cane fill and sensitivity run (§1b), the crushed share and DFPD context (§2), the Census-2011 join, parent proxy and D-47 thin-market fallback (§4; **you set N**), and D-48 block shares with/without city units (§5) | `notebooks/eda/03_district_table.ipynb` | assert cells (75 rows, unique LGD, coverage) | left joins onto a spine, `validate=`, Spearman | 2 |
| ☐ S9 | Seed `industrial_area_district.csv`: each of the 102 UPSIDA areas → LGD district, with evidence. Start from `data/interim/industrial_land/upsida_areas.csv` (EDA 16) | `dbt/seeds/industrial_area_district.csv` | `tests/test_seed_industrial_area.py`; `dbt/seeds/schema.yml` (relationship test to the spine) | hand-built crosswalks, recording evidence, dbt tests | 2 |
| ☐ S11 | EDA step 4: each variable alone (distribution, spread between districts, outliers, trend) | `notebooks/eda/04_variables.ipynb` (skeleton to come from Claude) | assert cells | reading distributions, the keep rule | 2 |
| ☐ S12 | EDA step 8: cost model, hard filters, ₹/t ranges, rank ranges, confidence, naive baseline | `notebooks/eda/08_cost_model.ipynb` (skeleton to come) | assert cells | sensitivity runs, Spearman, writing down reasons | 3 |
| ☐ S13 | EDA step 7: compare the ranking with the partner's sealed list. Open it only after S12; print counts, never the list | `notebooks/eda/07_ground_truth.ipynb` (skeleton to come) | assert cells | honest validation | 2 |
| ongoing | Log every gap/surprise | `docs/eda/data-quality-log.md` | review | data-quality discipline | 1 |
| ☐ | Stretch: make `size_class` table-driven (one constant of thresholds; decided 24 Nov) | `src/up_siting/profiles/derive.py` | existing `test_size_class_*` | data over code | 1 |

## Done

| ✓ | Item | Done | Review notes |
|---|---|---|---|
| ☑ | Manual downloads | 2026-12-18 | Done with Praneet; every file has a manifest row. Circle rates skipped; DES APY and ICRISAT stay optional. |
| ☑ | `plot_acres(land, tpd)` | 2026-11-24 | Correct; error names the missing field. |
| ☑ | `size_class(acres)` | 2026-11-24 | Correct, half-open boundaries. Interview angle: why `<` not `<=` at each threshold. |
| ☑ | `annual_output_tonnes(profile, tpd)` | 2026-11-24 | Correct. |
| ☑ | `annual_feedstock_tonnes(profile, tpd)` | 2026-11-24 | Correct; reuses `annual_output_tonnes`. A loop is the right call here (it has to raise with the material's name). |
| ☑ | `map_to_lgd(df, name_col, name_map)` | 2026-11-24 | Passes; good use of `validate="many_to_one"` plus an explicit row-count check. Three follow-ups found in review (row above). |
