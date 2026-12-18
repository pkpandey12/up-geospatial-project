# Data sources

One row per source. A source must be listed here **before** a notebook uses it (notebook 02
checks) and before a file can be registered (`make register` copies the licence from the
row below). `source_id` is the folder name under `data/raw/` and the prefix of its dbt
models later.

Licence column: the licence's name **and** where you read it. "Unknown" is allowed while
exploring, but it is flagged ⚠ and a source can't be *kept* for the model (EDA step 6)
until it's resolved, because the repo may go public and the tool may be used commercially.

Details per source (file names, columns, coverage, alternatives): `docs/eda/sources-register.md`.
How to download each one: `docs/eda/downloads.md`.

## In use or planned (Phase 1)

| source_id | Name | Publisher | URL | Format | Grain → district | Period | Licence (and where stated) | Status |
|---|---|---|---|---|---|---|---|---|
| `lgd` | Local Government Directory: Districts of Uttar Pradesh | Ministry of Panchayati Raj, GoI | https://lgdirectory.gov.in/ (Download Directory → Districts of a State) | PDF | District; **LGD district code** (the project's key) | Snapshot 2026-11-21 | **GODL-India** (Government Open Data License – India): LGD is published on data.gov.in under NDSAP; redistribution allowed with attribution. Attribution below. | In use (EDA 01) |
| `apy_idp` | Crop-wise Area, Production & Yield, two resources: DES (1997-98 to 2022-23) and UPAG (2013-14 to 2024-25) | India Data Portal (ISB), from DES / UPAg, MoA&FW | https://ckandev.indiadataportal.com/dataset/area-production-yield-apy | CKAN datastore API → CSV (UP rows only) | District name + LGD district code | 1997-98 to 2024-25 | **ODC-By 1.0** (Open Data Commons Attribution; CKAN `license_title` of the dataset). Underlying DES/UPAg data: GoI, terms not stated on the mirror | Loaded (EDA 10) |
| `apy_des` | DES crop APY report (official, for a 2024-25 check if UPAG lags) | DES, MoA&FW | https://data.desagri.gov.in/website/crops-apy-report-web | Excel/CSV export | District × season | to 2024-25 (to check) | ⚠ Unknown: not stated (to check on the portal) | Card only (optional) |
| `sansad_cane` | Lok Sabha unstarred Q 324 (2 Dec 2025): district sugarcane yield (Annex I), mills with district (Annex II) | Lok Sabha Secretariat | https://eparlib.sansad.in/bitstream/123456789/3015866/1/AU324_dfOACC.pdf | PDF | District (75); mill → district | 2012-13 to 2023-24 | ⚠ Not stated; a public parliamentary record (check the eparlib terms) | Loaded (EDA 13): `cane_yield_q324.parquet` 900 rows (75 × 12 years), `mill_dues_q324.parquet` 28 rows; parser `extract/sansad.py`. Adds nothing APY lacks (DQ-019) |
| `icrisat_dld` | ICRISAT–TCI District Level Database (apportioned) | ICRISAT, Cornell TCI | https://tci.cornell.edu/data | CSV/Excel | District on 1966 boundaries | 1966–2017 | ⚠ "Open access" per PM register; exact terms to read on download | Card (low priority) |
| `sugar_mills` | Sugar mills: district, TCD, crushing, recovery, molasses (hand-built list) | UP Cane Development; company annual reports | https://upcane.gov.in/ (to check); annual reports | PDF / web → hand-built CSV | Mill → district | 2024-25 | ⚠ Not stated (upcane.gov.in); government publication | No mill list in the registered files. Loaded the cane department's state series instead (EDA 14): `cane_key_statistics_up.parquet`, 8 measures × 10 seasons; parser `extract/upcane.py`. A hand-built mill list is a decision (session 3 report) |
| `dfpd_distilleries` | DFPD approved ethanol interest-subvention projects 2018–22 | Dept of Food & Public Distribution | https://dfpd.gov.in/WriteReadData/Other/annexure-dir-sug-I.pdf | PDF | Plant → district (district in unit name) | 2018–22 | ⚠ Not stated | Loaded (EDA 14): `ethanol_projects_up.parquet`, 188 UP proposals; district found for 62 (DQ-021); parser `extract/dfpd.py` |
| `cgwb_gw` | Dynamic Ground Water Resources of UP (block categories) | Central Ground Water Board | https://cgwb.gov.in/cgwbpnm/publication-detail/1534 | PDF (block tables); INGRES export | Block listed under district | 2024 (2025 if found) | ⚠ Not stated in either report (GWRE 2024 UP state report; GWRA 2025 national report). Government publication; cite CGWB | Loaded (EDA 12): `gw_blocks.parquet`, 836 units × 2024 (with stage %) and 2025 (category only), all 75 districts; parser `extract/cgwb.py`. The stage table is **Annexure V**, not VII (DQ-018). Fixture excerpt committed, pending the licence decision |
| `terrasetu_gw` | District groundwater extraction: stage of extraction %, annual extraction, safe limit, category, per CGWB assessment year (2009–2025) | Central Ground Water Board, via TerraSetu's public pages | https://www.terrasetu.com/groundwater/state/uttar-pradesh | HTML page per district; `uv run fetch-terrasetu` | District (TerraSetu slug → LGD) | 2009–2025 | Underlying data: CGWB (no licence stated, as for `cgwb_gw`). Site content © TerraSetu (terms: its text and designs are its IP; no scraping clause; robots.txt allows these pages). Cite CGWB as the source and TerraSetu as the mirror; ⚠ check with TerraSetu or switch to INGRES before publishing | Loaded via scraper (extractor) |
| `igrs_circle_rates` | Circle rates (*mulyankan suchi*), sample of 10–15 districts | Stamps & Registration Dept, UP (IGRS UP) | https://igrsup.gov.in/igrsup/getUploadedRateList | PDF per sub-registrar office (captcha) | Sub-registrar area → district | Revised per district | ⚠ Not stated | Skipped in Phase 1 (18 Dec 2026) |
| `industrial_land` | Industrial-area rates: UPEIDA 2025 EOI nodes; UPSIDA plot lists | UPEIDA, UPSIDA | https://invest.up.gov.in/wp-content/uploads/2025/07/UPEIDA-16x25-1.pdf | PDF brochure | Park → district | 2025 | ⚠ Not stated (UPSIDA Land Bank site; UPEIDA brochure) | UPSIDA plots loaded (EDA 16): `upsida_plots.parquet` 3,984 plots in 102 areas, 16 regional offices, no LGD mapping (DQ-014, DQ-023); parser `extract/upsida.py`. UPEIDA brochure not parsed |
| `wikidata_hq` | District headquarters and their coordinates | Wikidata | https://query.wikidata.org/ (SPARQL, P12746 LGD District Code, P36 capital, P625 coordinates) | JSON | LGD district code → HQ point | Live; snapshot 2026-11-24 | **CC0 1.0** (Wikidata structured data, https://www.wikidata.org/wiki/Wikidata:Licensing) | Loaded (EDA 11) |
| `nasa_power` | NASA POWER daily point data at district HQs | NASA Langley Research Center | https://power.larc.nasa.gov/api/temporal/daily/point | CSV per point | HQ point → district | 2015-01-01 to 2024-12-31 | **CC BY 4.0** (stated in https://power.larc.nasa.gov/llms.txt) | Loaded (EDA 11) |
| `fci_rice_price` | FCI rice price for distilleries under OMSS (national constant) for ESY 2026-27 | DFPD / FCI (PIB press releases) | https://pib.gov.in/ (search "rice ethanol OMSS") | Press release | Nation (constant) | ESY 2026-27 | n/a: a published price, typed into the profile with its source | Constant (to find) |
| `niti_ethanol_roadmap` | Roadmap for Ethanol Blending in India 2020-25 (yield per tonne by feedstock) | NITI Aayog | https://www.niti.gov.in/ | PDF | n/a (profile constants) | 2021 | ⚠ Not stated (government report); a few numbers cited | Checked (card D-E12, 18 Dec 2026): Table 4.1 (printed p. 25) agrees with `ethanol.yaml` yields within 10%; provenance updated |
| `cane_sap` | UP state-advised cane price (statewide constant) | UP Govt (press reports) | https://www.tribuneindia.com/news/business/up-hikes-rs-30-per-quintal-sugarcane-prices-for-2025-26-season | News report | State | 2025-26 (2026-27 pending) | n/a: a published price, typed into the profile with its source | Constant |
| `agmarknet_ceda` | Agmarknet daily mandi prices by market (wheat, paddy, rice, maize; broken rice has no UP data) | DMI, MoA&FW, via CEDA Ashoka mirror | https://api.ceda.ashoka.edu.in/documentation/ | JSON API, Bearer key (free, email OTP); `uv run fetch-ceda` | Market → Census 2011 district id (71 UP districts) | 2001 onward; ends 2025-10-30 (DQ-011) | **CC BY-ND 4.0**, non-commercial use only, credit "CEDA, Ashoka University" (https://ceda.ifre.org.in/republish-policy/, read 18 Dec 2026). ⚠ The same page says data "may be adapted", which ND forbids: ask CEDA before publishing derived tables. Fine for the non-commercial viability study; license or replace (data.gov.in Agmarknet) before commercial use | Loaded via API (extractor) |
| `uperc_tariff` | UPERC tariff order FY 2026-27 (HV-2) | UPERC; DISCOMs | https://pvvnl.org/public/en/20/53/Tariff-Order | PDF | State | FY 2026-27 | Public regulatory order (no licence stated) | Constant |
| `sansad_odop` | Lok Sabha Q 493 (28 Nov 2024), Annex II: food ODOP by district | Lok Sabha Secretariat | https://eparlib.sansad.in/bitstream/123456789/3002968/1/AU493_IWvd2Q.pdf | PDF | District | 2024 | ⚠ Not stated; public parliamentary record | Card (reference) |
| `livestock_census` | 20th Livestock Census 2019, UP district-wise | DAHD, via AIKosh | https://aikosh.indiaai.gov.in/home/datasets/details/uttar_pradesh_district_wise_livestock_population_details_20th_livestock_census_2019.html | CSV/XLSX | District | 2019 (21st census: check) | ⚠ PM register says OGL-India; confirm on the AIKosh page | Loaded (EDA 15): `livestock_2019_long.parquet` 825 rows (75 districts × 11 species), keyed on `census_2011_code`, no LGD mapping (DQ-015) |
| `residue_ratios` | Residue-to-crop ratios (MNRE/ASCI study; IIT Bombay 2023) | MNRE/ASCI; journal article | https://samarth.powermin.gov.in/content/policies/8233f67e-8817-4a95-813b-abda2b3052fa.pdf | PDF | Crop | 2015–18 base | ⚠ Not stated (gov report); journal: publisher terms. Ratios are facts and go into the profile with a citation | Card (CBG) |
| `cbg_plants` | Existing CBG / biogas plants (GOBARdhan list; CSE UP landscape report) | DDWS (GOBARdhan); CSE | https://gobardhan.sbm.gov.in/plants-list | Web table export; PDF | Plant → district | 2021–2026 (status dates) | ⚠ Not stated | GOBARdhan list scraped 18 Dec 2026 (public list pages, UP filter; export needs login); CSE report registered |

## Phase 2 sources (recorded now, not used in Phase 1)

| source_id | Name | Publisher | URL | Format | Grain → district | Period | Licence (and where stated) | Status |
|---|---|---|---|---|---|---|---|---|
| `lgd_ogd` | LGD district list, monthly, with an API (free key) | MoPR via data.gov.in (OGD Platform India) | https://www.data.gov.in/ (search "Local Government Directory district"; API key from your data.gov.in account) | JSON/CSV API | District; LGD code | Monthly | **GODL-India** (data.gov.in, NDSAP) | Phase 2 extractor replaces the manual `lgd` PDF |

## Attribution

Required by the licences above; repeat it wherever the data is redistributed (README of a
public repo, results page, fixture READMEs).

- **LGD** (`lgd`, `lgd_ogd`): "Local Government Directory, Ministry of Panchayati Raj,
  Government of India, published under the Government Open Data License – India (GODL-India)."
  Applies to `tests/fixtures/lgd/` and the seeds in `dbt/seeds/` derived from it.
- **India Data Portal** (`apy_idp`): "Area, Production, Yield (APY), India Data Portal (ISB),
  licensed under the Open Data Commons Attribution License (ODC-By 1.0); original data DES /
  UPAg, Ministry of Agriculture & Farmers Welfare."
- **NASA POWER** (`nasa_power`): "These data were obtained from the NASA Langley Research
  Center (LaRC) POWER Project funded through the NASA Earth Science/Applied Science Program."
  (CC BY 4.0)
- **Wikidata** (`wikidata_hq`): CC0, no attribution required; credited anyway.

## How to download a source (Phase 1 convention)

1. Follow the source's card in `docs/eda/downloads.md`.
2. Register the file: `make register SRC=<source_id> FILE=<path> URL=<url>`. It copies the
   file into `data/raw/<source_id>/ingest_date=<today>/` (never edit files there) and appends
   a line to `data/raw/<source_id>/_manifest.jsonl` (sha256, bytes, URL, time, licence).
3. Note anything odd (captchas, partial years, units) in `NOTES="..."` and the data-quality log.

Learn: `docs/learn/raw-manifest.md`.
