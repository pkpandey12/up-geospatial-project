"""Joining Census-2011-keyed sources to the LGD spine (DQ-015).

Several sources key districts by the **Census 2011 district code**, not the LGD code: the
20th Livestock Census (`ref_district_id`), CEDA Agmarknet (district id). Both are 3-digit
numbers in the same range as LGD codes, and 56 of the 71 UP Census codes are *also* valid
LGD codes for a **different** district (Census 151 = Pilibhit; LGD 151 = Jalaun). A join on
the LGD code would succeed silently and be wrong. So: join on the spine's own
`census_2011_code` column, never on `lgd_district_code`.

The four districts created after 2011 (Amethi, Hapur, Sambhal, Shamli; LGD prints "000",
the spine stores a blank `census_2011_code`, DQ-003) have no Census code. Sources that list
them use some other id (the livestock census: 663, 672, 680, 682), so they are found by name
instead.
"""

import pandas as pd


def map_census2011_to_lgd(
    df: pd.DataFrame,
    code_col: str,
    name_col: str,
    spine: pd.DataFrame,
    name_map: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Attach `lgd_district_code` to a Census-2011-keyed table, by code first, then by name.

    Inputs:  df, the source table; code_col, its Census 2011 district code column (int or
             text such as "151"); name_col, its district-name column; spine,
             dbt/seeds/lgd_district_spine.csv (lgd_district_code, census_2011_code);
             name_map, dbt/seeds/district_name_map.csv (for map_to_lgd).
    Returns: (mapped, unmatched)
             mapped    = df plus `lgd_district_code` (Int64) and `lgd_match`, one of
                         "census_2011_code", "name" or <NA>; SAME rows, SAME order as df.
             unmatched = the rows of df that found no code by either route.
    Edge cases:
      - A blank (or 0) Census code means "no code" (post-2011 districts): never join on it,
        in the spine or in the source.
      - A code that matches the spine wins over the name; the name is used ONLY for rows
        whose code is not a Census 2011 code of UP.
      - If code and name both match but disagree, the code wins: names are older forms
        (Allahabad, Faizabad) and still map to the right district, so a disagreement means a
        bad code; list such rows by printing them (or return them: your choice, test it).
      - Never use lgd_district_code as a join key here. Do not modify df.
    Practises: keys vs look-alike keys, ordered fallbacks, row-count invariants.
    """
    # 1. Copy df. Make a clean integer key from code_col (pd.to_numeric, errors="coerce").
    # 2. From the spine, take (census_2011_code -> lgd_district_code) for codes > 0 only;
    #    check it is one-to-one (validate=) and left-join on the clean key.
    # 3. Set lgd_match = "census_2011_code" where that join found a code.
    # 4. For the rows still without a code, call map_to_lgd (common/names.py) on name_col,
    #    pass name_map.copy(), and fill lgd_district_code + lgd_match = "name".
    # 5. Check the row count did not change; build `unmatched`; return (mapped, unmatched).
    raise NotImplementedError("TODO(sage): implement map_census2011_to_lgd")
