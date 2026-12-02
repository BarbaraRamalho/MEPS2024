"""Step 6: list every table in outputs/ and mark which ones feed the dashboard.

Writes outputs/dashboard_manifest.csv (open it in Excel). "Fed to the dashboard" is read from the load("...") calls in
app/dashboard.py, so the list cannot drift out of date. If the dashboard loads a table that is not described below,
this script stops with an error, so the descriptions stay complete.

Run from the project folder, after the notebook:   .venv/bin/python scripts/01_dashboard_manifest.py
"""
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
PAGE = "Dashboard (one page)"

# Where the dashboard uses each table (only tables the dashboard loads)
USED = {
    "profiles_description": (PAGE, "Heat map 'What are they like?'"),
    "profiles_pca_coords": (PAGE, "Scatter, one dot per adult"),
    "profiles_pca_loadings": (PAGE, "Scatter, what the axes mean (help text)"),
    "profiles_pca_variance": (PAGE, "Scatter, share of variation shown (help text)"),
    "outcomes_by_profile": (PAGE, "Size bars; decision cards (cost per adult); Decision B funnel (size of the No-contact profile)"),
    "spend_concentration": (PAGE, "Stacked bars (adults, spending, costliest adults); decision cards A and C"),
    "readiness_waterfall": (PAGE, "Caption under the cards: people analysed, US adults represented"),
    "readiness_gate": (PAGE, "Top-10% share and threshold (context line under the title bar)"),
    "q4_sick_disengaged": (PAGE, "Decision B: card, funnel, and the chart of who the disengaged are"),
}

# What every table is (all files in outputs/)
WHAT = {
    "meps_data_dictionary": "Plain-English meaning and role of each extract column",
    "meps_extract_2024": "Short list of 39 columns from the MEPS file, raw codes",
    "meps_variable_catalogue": "Every column in the MEPS file with its official label",
    "readiness_circularity": "Correlation of visit counts with spending (leakage screen)",
    "readiness_gate": "The 24 data readiness checks with pass or flag",
    "readiness_missing_codes": "Share of missing codes per column and how each is handled",
    "readiness_outcomes": "Outcome counts and rates (ER, inpatient, high-cost, zero spend)",
    "readiness_representation": "Group sizes and event counts for the fairness groups",
    "readiness_waterfall": "Cohort steps: all people, adults, analysis cohort",
    "readiness_zero_weight": "How zero-weight adults differ from the analysis cohort",
    "features_care_pattern": "Counts of people by care pattern (no contact, routine only, ...)",
    "features_circularity": "Circularity re-screen after the features were built",
    "features_imputation_log": "Which values were filled in, and how many",
    "features_person_level": "One row per adult with engineered features",
    "features_summary": "Summary statistics of the clustering inputs",
    "profiles_description": "Average characteristics and size of each profile",
    "profiles_pca_coords": "Two-axis coordinates of each adult for the scatter plot",
    "profiles_pca_loadings": "How each input drives the two scatter axes",
    "profiles_pca_variance": "Share of variation captured by each scatter axis",
    "scored_person_level": "One row per adult with features and assigned profile",
    "cluster_imputation_check": "Share of each profile with filled-in values",
    "cluster_k5_sensitivity": "Result of using 5 profiles instead of 4",
    "cluster_k_selection": "Stability and silhouette for each number of profiles",
    "cluster_profile_stability": "How stable each profile is across resamples",
    "cluster_validation": "Silhouette, stability and agreement with other methods",
    "outcomes_by_profile": "Cost, ER use and other outcomes per profile, with intervals",
    "spend_concentration": "Each profile's share of adults, spending and high-cost adults",
    "q4_sick_disengaged": "Sick-but-disengaged adults: size, traits and comparison group",
    "fairness_adjusted_bootstrap_check": "Survey-bootstrap check of the adjusted race results",
    "fairness_adjusted_race_standardised": "Adjusted no-contact rate by race (standardised)",
    "fairness_adjusted_unmet_need": "Odds ratios from the adjusted no-contact model",
    "fairness_profile_mix": "Share of each group falling in each profile",
    "fairness_unmet_need": "No-contact gap among high-need adults, by group (notebook evidence; not shown in the dashboard)",
    "fairness_unmet_observed_vs_adjusted": "No-contact rate by group, observed and adjusted (notebook evidence; not shown in the dashboard)",
    "fairness_within_profile": "ER use and spending gaps by group within each profile (notebook evidence; not shown in the dashboard)",
    "playbook": "Proposed action, owner, timing, KPI and baseline per profile",
    "sensitivity_high_cost_threshold": "Results with other definitions of high-cost",
    "sensitivity_q4_definition": "Results with other definitions of sick but disengaged",
    "sensitivity_scaling": "Profile stability with other input scalings",
    "sensitivity_zero_weight": "Results when zero-weight adults are included",
}

loaded = set(re.findall(r'load\("([a-z0-9_]+)"\)', (ROOT / "app" / "dashboard.py").read_text()))
missing = loaded - set(USED)
if missing:
    raise SystemExit(f"The dashboard loads tables that are not described in USED: {sorted(missing)}")
unused_listed = set(USED) - loaded
if unused_listed:
    raise SystemExit(f"Listed in USED but the dashboard no longer loads them: {sorted(unused_listed)}")

rows = []
for f in sorted(OUT.glob("*/*.csv")):
    name = f.stem
    if name not in WHAT:
        raise SystemExit(f"{f.relative_to(OUT)} has no description in WHAT")
    df = pd.read_csv(f)
    page, element = USED.get(name, ("", ""))
    rows.append(dict(folder=f.parent.name, file=f.name, fed_to_dashboard="YES" if name in loaded else "no",
                     dashboard_page=page, dashboard_element=element, what_it_is=WHAT[name], rows=len(df), columns=df.shape[1]))
man = pd.DataFrame(rows)
man = man.assign(_no=man.fed_to_dashboard.ne("YES")).sort_values(["_no", "folder", "file"]).drop(columns="_no")   # dashboard tables first
man.to_csv(OUT / "dashboard_manifest.csv", index=False)
print(f"{len(man)} tables listed; {int((man.fed_to_dashboard == 'YES').sum())} feed the dashboard -> outputs/dashboard_manifest.csv")
