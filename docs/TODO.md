# Standing task list

One page: what is open, who owns it, what it waits for. Refreshed **24 Dec 2026**. Update it
at the end of every session; tick or delete a row when it lands on `main`.
Sage's items in detail (files, tests, concepts): [TODO-sage.md](TODO-sage.md). Parked for
later phases: [TODO-later.md](TODO-later.md).

**Deadline: go / pivot decision, 1 Jan 2027.** All planned source loaders are done. The
joins, the per-variable analysis, the partner check and the cost model (EDA steps 2, 4–8)
are not. Shortest path: S1–S5 → EDA 03 → EDA 08, with the partner's inputs (P2) arriving
before EDA 08.

## Praneet / PM

| # | Task | Blocks | State |
|---|---|---|---|
| P1 | Tell the PM chat: the GitHub repo was already public when D-53 was agreed. The groundwater figures are CGWB's, so no TerraSetu email is needed (decided 24 Dec 2026); the CEDA half of D-53 stands | D-53 | To pass on |
| P2 | Partner inputs, planned for 15 Dec: feedstock route, KLPD range, land rule, water, power, operating days, plant life | EDA 08 | No file on this Mac |
| P3 | Partner's **sealed** good/avoid list and deal prices | EDA 07, bar 1 of go/pivot | No file on this Mac |
| P4 | Answer the 8 decisions in the [session 3 report](sessions/2026-12-18-session3.md). Needed for EDA 03/08: 1 (molasses basis), 6 (city units), 7 (NITI prices), 8 (UPSIDA zero prices). The recommended options are already written into EDA 03 for 1, 6 and 8 | EDA 03, 08 | Open |
| P5 | If Sage works on another machine: get `data/raw/` and `data/interim/` to it privately (git-ignored, so a clone has neither) | EDA 02, 03 | To confirm |
| P6 | Agree a fallback if 1 Jan can't be met: move the date, or decide on ethanol alone | Go / pivot | Open |

## Sage

| # | Task | Needs | Diff. |
|---|---|---|---|
| S1 | `map_to_lgd` review follow-ups | — | 1 |
| S2 | `effective_input_ratio` | — | 1 |
| S3 | `route_feedstock_tonnes` | — | 1 |
| S4 | `map_census2011_to_lgd` | — | 2 |
| S5 | Alias `gautam-buddh-nagar` (DQ-016) | — | 1 |
| S6 | EDA 02, coverage audit | S4 for CEDA and livestock | 2 |
| S7 | EDA 03 §1, §2, §3, §5 | — | 2 |
| S8 | EDA 03 §4, maize prices; choose N (D-47) | S4 | 2 |
| S9 | Seed `industrial_area_district.csv` (102 areas), then EDA 03 §6 | — | 2 |
| S10 | EDA 03 §7–§10: join, coverage, redundancy, findings | S7, S8 (S9 can follow) | 2 |
| S11 | EDA 04, each variable alone | S10, C1 | 2 |
| S12 | EDA 08, cost model, naive baseline, rank ranges | S2, S3, S10, C1, C2, P2 | 3 |
| S13 | EDA 07, check against the sealed list | S12, P3, C1 | 2 |

## Claude

| # | Task | Needs |
|---|---|---|
| C1 | Skeletons (pseudocode + asserts) for EDA 04, 07 and 08; none exists yet | — |
| C2 | Public stand-ins, confidence weak, for the null ethanol inputs EDA 08 needs (water, power, operating days, plant life, KLPD, land rule), plus the FCI rice price | — ; P2 replaces them |
| C3 | CBG residue ratios from MNRE/ASCI (card D-C2) and the other null CBG inputs into `cbg.yaml` | — |
| C4 | Hints and review as Sage's items land | Sage |

## Only if a decision calls for it

- Sugar mill list by hand (decision 2): only if the partner is on the molasses route.
- Distillery locations from the OMC allocation lists (decision 3): once existing capacity
  becomes a cost term.
- DES APY 2024-25 (card D-E1b): only if DQ-006 matters. ICRISAT (D-E3): history only.
