# Deferred work (not now)

*Refreshed 24 Dec 2026. Open Phase 1 work: [TODO.md](TODO.md).*

Items decided but parked for a later phase. Don't start them early; move an item into the
session scope only when its phase begins.

## Phase 2 (January 2027)

| Item | Why | Notes |
|---|---|---|
| Pin `imresamu/postgis` to an exact tag or digest | Reproducible builds; a moving `17-3.6` tag can change under us | `docker-compose.yml` and `.devcontainer/`; record the digest in `docs/learn/docker.md` |
| CI: Linux on every push; macOS, Windows and Dev Container jobs only on PRs to `main` and weekly (`schedule`) | Cut CI minutes and wait time; the cross-platform risk is low once setup is stable | `.github/workflows/ci.yml`; `on: push` + `pull_request: branches: [main]` + `schedule` |
| LGD from the data.gov.in API (`lgd_ogd`) replaces the manual PDF | Monthly updates without a manual download | Free API key → environment secret, never in `.env.example` values |
| Move the notebook fetchers (EDA 10, 11) into `src/up_siting/extract/`, following the HTTP extractor worked example | The worked example arrived early: `extract/ceda.py` (18 Dec 2026, decided by the user because the CEDA portal download failed) | Same manifest (`register_file(..., fetched_by="extractor")`); EDA 10/11 become pseudocode for Sage |
| Airflow task wrapping `extract.ceda.fetch()` (monthly schedule) | CEDA refreshes monthly; the fetch is already resumable and idempotent | Key → Airflow connection/secret, never in the DAG file |
| Strip control characters in loaders (DQ-001) | Postgres rejects NUL bytes | All text columns |
| Port the GOBARdhan one-off into `extract/gobardhan.py` with a fixture test | A one-off isn't reproducible | Dedupe on `project_id` (DQ-016). The first version dropped one row per page |
| Choose a `LICENSE` for the code | The repo is public without one, so nobody may legally reuse it | Code only; data keeps its publishers' terms |
| CEDA commercial licence | The current terms are non-commercial | Before any paid use |

## Later data, if CBG or land needs it

SATAT lists (commercial CBG plants), the CSE report's plant table, the UPEIDA brochure's 33
nodes, IGRS circle rates for 3–4 districts, district wheat prices (DQ-013).

## Geography stage (after the MVP)

District boundaries (geopandas), OpenStreetMap, road density, market-access distances,
substation filter (CEA lists), block-level drill-down.
